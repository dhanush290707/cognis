"""Cascading operational and financial business impact calculator.

Translates AI engine predictions (machine failures, isolation-forest anomalies,
material shortages, workforce shortages, and quality deviations) into downstream
production-line impact, customer order schedule delays, and INR financial exposure.

All financial amounts are reported in INR.

Prototype Modeling Assumptions:
- Workforce availability ratio approximates production capacity on assigned lines.
- Single-machine failures reduce line capacity proportionally (``1 / N`` machines
  on the line) unless ``DecisionEngineConfig.machine_line_impact_mode`` is set to
  ``"full_stop"``.
- Customer orders sharing a production line are scheduled sequentially by
  priority tier descending, then earliest delivery deadline ascending, preventing
  double-counting of line capacity.
- ``expected_financial_loss`` is computed ONLY for RF machine failure predictions
  with a valid probability estimate, and represents a prototype risk-weighted
  estimate from uncalibrated synthetic ML scores—not a validated actuarial
  expectation. Deterministic operational risks and anomaly-only predictions
  always set ``expected_financial_loss = None``.

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import networkx as nx

from decision_engine.config import DEFAULT_DECISION_CONFIG, DecisionEngineConfig
from decision_engine.dependency_graph import (
    NODE_TYPE_LINE,
    NODE_TYPE_QUALITY,
    build_dependency_graph,
    get_affected_customer_orders,
    get_affected_production_lines,
    get_dependency_path,
    make_node_id,
    resolve_entity_node,
)
from shared.enums import DisruptionType, OrderPriority
from shared.schemas import (
    BusinessImpact,
    CustomerOrder,
    DisruptionAlert,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
)

_PRIORITY_RANK: dict[OrderPriority, int] = {
    OrderPriority.CRITICAL: 3,
    OrderPriority.HIGH: 2,
    OrderPriority.MEDIUM: 1,
    OrderPriority.LOW: 0,
}


@dataclass(frozen=True)
class OrderImpactDetail:
    """Before/after schedule projection for a single customer order."""

    order_id: str
    production_line_id: str
    remaining_quantity: int
    priority: OrderPriority
    delivery_deadline: datetime
    baseline_completion_time: datetime | None
    post_disruption_completion_time: datetime | None
    delay_added_hours: float
    projected_to_miss_deadline: bool
    newly_delayed: bool
    penalty_applied_inr: float


@dataclass(frozen=True)
class ImpactAssessment:
    """Detailed breakdown accompanying a ``BusinessImpact`` calculation."""

    business_impact: BusinessImpact
    disruption_category: str
    is_anomaly_only: bool
    dependency_path: list[str]
    order_impacts: list[OrderImpactDetail] = field(default_factory=list)
    downtime_cost_inr: float = 0.0
    order_penalty_cost_inr: float = 0.0
    rework_scrap_cost_inr: float = 0.0
    disruption_metrics: dict[str, Any] = field(default_factory=dict)


def _normalize_utc(dt: datetime) -> datetime:
    """Ensure datetime comparisons never fail on naive vs timezone-aware inputs."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_anomaly_only_prediction(
    prediction: PredictionResult,
    config: DecisionEngineConfig,
) -> bool:
    """Distinguish Isolation Forest anomaly warnings from RF failure predictions."""
    if prediction.disruption_type != DisruptionType.MACHINE_FAILURE:
        return False
    if prediction.anomaly_score is None:
        return False
    if prediction.probability is None:
        return True
    return (
        prediction.probability < config.rf_activation_threshold
        and prediction.anomaly_score < 0.0
    )


def _completion_hours_over_segments(
    target_units: float,
    segments: list[tuple[float, float]],
    tail_rate: float,
) -> float | None:
    """Compute hours required to produce ``target_units`` across rate segments."""
    if target_units <= 0.0:
        return 0.0

    elapsed_hours = 0.0
    remaining = float(target_units)

    for seg_duration, seg_rate in segments:
        if seg_duration <= 0.0:
            continue
        effective_rate = max(0.0, float(seg_rate))
        producible = seg_duration * effective_rate
        if effective_rate > 0.0 and remaining <= producible + 1e-9:
            return elapsed_hours + (remaining / effective_rate)
        remaining -= producible
        elapsed_hours += seg_duration

    if tail_rate <= 0.0:
        return None
    return elapsed_hours + (remaining / tail_rate)


def _simulate_line_order_impacts(
    orders: list[CustomerOrder],
    line: ProductionLine,
    snapshot_timestamp: datetime,
    rate_segments: list[tuple[float, float]],
) -> list[OrderImpactDetail]:
    """Schedule active orders sequentially on a single line without double-counting capacity."""
    active_orders = [o for o in orders if o.remaining_quantity > 0]
    if not active_orders:
        return []

    t0 = _normalize_utc(snapshot_timestamp)
    baseline_rate = max(0.0, float(line.actual_units_per_hour))

    ordered = sorted(
        active_orders,
        key=lambda o: (
            -_PRIORITY_RANK[o.priority],
            _normalize_utc(o.delivery_deadline),
            o.order_id,
        ),
    )

    details: list[OrderImpactDetail] = []
    cumulative_units = 0.0

    for order in ordered:
        cumulative_units += float(order.remaining_quantity)
        deadline = _normalize_utc(order.delivery_deadline)

        baseline_hours = (
            cumulative_units / baseline_rate if baseline_rate > 0.0 else None
        )
        post_hours = _completion_hours_over_segments(
            cumulative_units,
            rate_segments,
            baseline_rate,
        )

        baseline_dt = (
            t0 + timedelta(hours=baseline_hours)
            if baseline_hours is not None
            else None
        )
        post_dt = (
            t0 + timedelta(hours=post_hours)
            if post_hours is not None
            else None
        )

        if baseline_hours is not None and post_hours is not None:
            delay_added = max(0.0, post_hours - baseline_hours)
        else:
            delay_added = 0.0

        projected_late = post_dt is None or post_dt > deadline
        baseline_on_time = baseline_dt is not None and baseline_dt <= deadline
        newly_delayed = baseline_on_time and projected_late
        penalty = float(order.delay_penalty) if (newly_delayed and order.delay_penalty > 0.0) else 0.0

        details.append(
            OrderImpactDetail(
                order_id=order.order_id,
                production_line_id=order.production_line_id,
                remaining_quantity=order.remaining_quantity,
                priority=order.priority,
                delivery_deadline=order.delivery_deadline,
                baseline_completion_time=baseline_dt,
                post_disruption_completion_time=post_dt,
                delay_added_hours=round(delay_added, 4),
                projected_to_miss_deadline=projected_late,
                newly_delayed=newly_delayed,
                penalty_applied_inr=round(penalty, 2),
            )
        )

    return details


def _empty_assessment(
    prediction: PredictionResult,
    *,
    is_anomaly_only: bool,
    reason: str,
) -> ImpactAssessment:
    return ImpactAssessment(
        business_impact=BusinessImpact(
            affected_production_lines=[],
            affected_customer_orders=[],
            estimated_downtime_hours=0.0,
            estimated_units_lost=0.0,
            estimated_financial_loss=0.0,
            expected_financial_loss=None,
        ),
        disruption_category=(
            "machine_anomaly" if is_anomaly_only else prediction.disruption_type.value
        ),
        is_anomaly_only=is_anomaly_only,
        dependency_path=[],
        disruption_metrics={"status": reason},
    )


def calculate_business_impact_details(
    prediction: PredictionResult,
    snapshot: PlantSnapshot,
    *,
    config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG,
    graph: nx.DiGraph | None = None,
) -> ImpactAssessment:
    """Compute detailed operational, order-level, and INR impact for a prediction."""
    dep_graph = graph if graph is not None else build_dependency_graph(snapshot, config=config)
    is_anomaly_only = _is_anomaly_only_prediction(prediction, config)

    start_node = resolve_entity_node(
        dep_graph,
        prediction.entity_id,
        prediction.disruption_type,
    )
    if start_node is None:
        return _empty_assessment(
            prediction,
            is_anomaly_only=is_anomaly_only,
            reason=f"Entity '{prediction.entity_id}' not found in snapshot dependency graph.",
        )

    affected_line_ids = get_affected_production_lines(
        dep_graph,
        start_node,
    )
    affected_order_ids = get_affected_customer_orders(
        dep_graph,
        start_node,
        active_only=True,
    )
    dep_path = get_dependency_path(
        dep_graph,
        start_node,
        active_orders_only=True,
    )

    lines_by_id = {line.production_line_id: line for line in snapshot.production_lines}
    orders_by_line: dict[str, list[CustomerOrder]] = {}
    for order in snapshot.customer_orders:
        orders_by_line.setdefault(order.production_line_id, []).append(order)

    total_equiv_downtime_hours = 0.0
    total_units_lost = 0.0
    total_downtime_cost_inr = 0.0
    total_rework_scrap_cost_inr = 0.0
    all_order_impacts: list[OrderImpactDetail] = []
    line_metrics: dict[str, Any] = {}

    for line_id in affected_line_ids:
        line = lines_by_id.get(line_id)
        if line is None:
            continue

        line_node = make_node_id(NODE_TYPE_LINE, line_id)
        actual_rate = max(0.0, float(line.actual_units_per_hour))
        downtime_rate_inr = max(0.0, float(line.cost_per_downtime_hour))

        rate_segments: list[tuple[float, float]] = []
        equiv_downtime = 0.0
        units_lost = 0.0
        rework_scrap_cost = 0.0

        if prediction.disruption_type == DisruptionType.MACHINE_FAILURE:
            edge_data = dep_graph.get_edge_data(start_node, line_node) or {}
            capacity_share = float(
                edge_data.get("capacity_share", config.default_machine_capacity_share)
            )
            capacity_share = min(1.0, max(0.0, capacity_share))

            if is_anomaly_only:
                duration = max(0.0, config.anomaly_inspection_duration_hours)
                reduction = min(
                    1.0,
                    max(0.0, capacity_share * config.anomaly_inspection_capacity_factor),
                )
            else:
                duration = max(0.0, config.machine_repair_duration_hours)
                reduction = capacity_share

            if actual_rate > 0.0 and duration > 0.0 and reduction > 0.0:
                equiv_downtime = duration * reduction
                units_lost = actual_rate * equiv_downtime
                rate_segments = [(duration, actual_rate * (1.0 - reduction))]

            line_metrics[line_id] = {
                "mode": "anomaly_inspection" if is_anomaly_only else "machine_failure",
                "duration_hours": round(duration, 4),
                "machine_capacity_share": round(capacity_share, 4),
                "effective_capacity_reduction": round(reduction, 4),
                "equivalent_downtime_hours": round(equiv_downtime, 4),
                "units_lost": round(units_lost, 2),
            }

        elif prediction.disruption_type == DisruptionType.MATERIAL_SHORTAGE:
            edge_data = dep_graph.get_edge_data(start_node, line_node) or {}
            available_qty = max(0.0, float(edge_data.get("available_quantity", 0.0)))
            consumption = max(0.0, float(edge_data.get("hourly_consumption", 0.0)))
            eta_hours = max(0.0, float(edge_data.get("replenishment_eta_hours", 0.0)))

            if consumption <= 0.0:
                if available_qty <= 0.0:
                    time_to_stockout = 0.0
                    shortage_duration = eta_hours
                else:
                    time_to_stockout = math.inf
                    shortage_duration = 0.0
            else:
                time_to_stockout = available_qty / consumption
                shortage_duration = max(0.0, eta_hours - time_to_stockout)

            reduction = min(1.0, max(0.0, config.material_stockout_capacity_reduction))
            if actual_rate > 0.0 and shortage_duration > 0.0 and reduction > 0.0:
                equiv_downtime = shortage_duration * reduction
                units_lost = actual_rate * equiv_downtime
                if time_to_stockout <= 0.0:
                    rate_segments = [(shortage_duration, actual_rate * (1.0 - reduction))]
                else:
                    rate_segments = [
                        (time_to_stockout, actual_rate),
                        (shortage_duration, actual_rate * (1.0 - reduction)),
                    ]

            line_metrics[line_id] = {
                "time_to_stockout_hours": (
                    None if math.isinf(time_to_stockout) else round(time_to_stockout, 4)
                ),
                "replenishment_eta_hours": round(eta_hours, 4),
                "shortage_duration_hours": round(shortage_duration, 4),
                "units_lost": round(units_lost, 2),
            }

        elif prediction.disruption_type == DisruptionType.WORKFORCE_SHORTAGE:
            edge_data = dep_graph.get_edge_data(start_node, line_node) or {}
            req_workers = max(0, int(edge_data.get("required_workers", 0)))
            avail_workers = max(0, int(edge_data.get("available_workers", 0)))
            deficit = max(0, req_workers - avail_workers)
            availability_ratio = (
                1.0
                if req_workers <= 0
                else min(1.0, max(0.0, avail_workers / req_workers))
            )
            capacity_reduction = max(0.0, 1.0 - availability_ratio)
            horizon = max(0.0, config.workforce_assessment_horizon_hours)

            if actual_rate > 0.0 and horizon > 0.0 and capacity_reduction > 0.0:
                equiv_downtime = horizon * capacity_reduction
                units_lost = actual_rate * equiv_downtime
                rate_segments = [(horizon, actual_rate * (1.0 - capacity_reduction))]

            line_metrics[line_id] = {
                "required_workers": req_workers,
                "available_workers": avail_workers,
                "worker_deficit": deficit,
                "workforce_availability_ratio": round(availability_ratio, 4),
                "capacity_reduction_ratio": round(capacity_reduction, 4),
                "assessment_horizon_hours": round(horizon, 4),
                "equivalent_downtime_hours": round(equiv_downtime, 4),
                "units_lost": round(units_lost, 2),
            }

        elif prediction.disruption_type == DisruptionType.QUALITY_DEVIATION:
            node_data = dep_graph.nodes.get(start_node, {})
            if node_data.get("node_type") == NODE_TYPE_QUALITY:
                defect_rate = min(1.0, max(0.0, float(node_data.get("defect_rate", 0.0))))
            else:
                defect_rate = 0.0

            acceptable = min(1.0, max(0.0, config.quality_acceptable_defect_rate))
            excess_defect_rate = max(0.0, defect_rate - acceptable)
            horizon = max(0.0, config.quality_assessment_horizon_hours)

            additional_rejected_units = 0.0
            if actual_rate > 0.0 and horizon > 0.0 and excess_defect_rate > 0.0:
                gross_units = actual_rate * horizon
                additional_rejected_units = gross_units * excess_defect_rate
                units_lost = additional_rejected_units
                equiv_downtime = horizon * excess_defect_rate
                rework_scrap_cost = (
                    additional_rejected_units
                    * max(0.0, config.scrap_or_rework_cost_per_unit_inr)
                )
                rate_segments = [(horizon, actual_rate * (1.0 - excess_defect_rate))]

            line_metrics[line_id] = {
                "defect_rate": round(defect_rate, 4),
                "acceptable_defect_rate": round(acceptable, 4),
                "excess_defect_rate": round(excess_defect_rate, 4),
                "assessment_horizon_hours": round(horizon, 4),
                "additional_rejected_units": round(additional_rejected_units, 2),
                "usable_output_reduction_units": round(units_lost, 2),
                "equivalent_downtime_hours": round(equiv_downtime, 4),
                "rework_or_scrap_cost_inr": round(rework_scrap_cost, 2),
            }

        downtime_cost = downtime_rate_inr * equiv_downtime
        line_order_impacts = _simulate_line_order_impacts(
            orders_by_line.get(line_id, []),
            line,
            snapshot.timestamp,
            rate_segments,
        )

        total_equiv_downtime_hours += equiv_downtime
        total_units_lost += units_lost
        total_downtime_cost_inr += downtime_cost
        total_rework_scrap_cost_inr += rework_scrap_cost
        all_order_impacts.extend(line_order_impacts)

    total_order_penalty_inr = sum(o.penalty_applied_inr for o in all_order_impacts)
    total_financial_loss_inr = (
        total_downtime_cost_inr + total_rework_scrap_cost_inr + total_order_penalty_inr
    )

    # Expected financial loss is populated ONLY for RF machine failure model
    # estimates (never for deterministic operational risks or anomaly-only alerts).
    # Prototype note: uses uncalibrated synthetic ML scores as a risk weight,
    # not a validated actuarial expectation.
    expected_financial_loss: float | None
    if (
        prediction.disruption_type == DisruptionType.MACHINE_FAILURE
        and not is_anomaly_only
        and prediction.probability is not None
    ):
        expected_financial_loss = round(
            float(prediction.probability) * total_financial_loss_inr,
            2,
        )
    else:
        expected_financial_loss = None

    business_impact = BusinessImpact(
        affected_production_lines=affected_line_ids,
        affected_customer_orders=affected_order_ids,
        estimated_downtime_hours=round(total_equiv_downtime_hours, 4),
        estimated_units_lost=round(total_units_lost, 2),
        estimated_financial_loss=round(total_financial_loss_inr, 2),
        expected_financial_loss=expected_financial_loss,
    )

    return ImpactAssessment(
        business_impact=business_impact,
        disruption_category=(
            "machine_anomaly" if is_anomaly_only else prediction.disruption_type.value
        ),
        is_anomaly_only=is_anomaly_only,
        dependency_path=dep_path,
        order_impacts=all_order_impacts,
        downtime_cost_inr=round(total_downtime_cost_inr, 2),
        order_penalty_cost_inr=round(total_order_penalty_inr, 2),
        rework_scrap_cost_inr=round(total_rework_scrap_cost_inr, 2),
        disruption_metrics=line_metrics,
    )


def calculate_business_impact(
    prediction: PredictionResult,
    snapshot: PlantSnapshot,
    *,
    config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG,
    graph: nx.DiGraph | None = None,
) -> BusinessImpact:
    """Compute downstream affected lines, customer orders, downtime, and loss in INR.

    Uses the NetworkX dependency graph to trace affected production lines and
    customer orders. Sets ``expected_financial_loss`` to ``None`` for
    deterministic operational risks, anomaly-only predictions, or when
    ``prediction.probability`` is ``None``.

    Args:
        prediction: Disruption prediction result for an entity.
        snapshot: Current plant operational snapshot.
        config: Optional DecisionEngineConfig overriding prototype assumptions.
        graph: Optional prebuilt NetworkX dependency graph for reuse across alerts.

    Returns:
        BusinessImpact quantified in INR, hours, and units.
    """
    return calculate_business_impact_details(
        prediction,
        snapshot,
        config=config,
        graph=graph,
    ).business_impact


def calculate_portfolio_exposure_inr(alerts: Sequence[DisruptionAlert]) -> float:
    """Compute overlap-adjusted plant financial exposure in INR across alerts.

    Prevents blind double-counting when multiple concurrent disruptions impact
    the same production line(s): disjoint line exposures accumulate additively,
    while overlapping line exposures only add incremental cost above the line's
    already-accounted exposure.
    """
    if not alerts:
        return 0.0

    def _effective_loss(alert: DisruptionAlert) -> float:
        imp = alert.business_impact
        raw = (
            imp.expected_financial_loss
            if imp.expected_financial_loss is not None
            else imp.estimated_financial_loss
        )
        return max(0.0, float(raw))

    def _sort_key(alert: DisruptionAlert) -> tuple[int, float]:
        line_count = len(set(alert.business_impact.affected_production_lines))
        # Evaluate single-line exposures before multi-line exposures so
        # per-line ceilings are tighter and multi-line alerts only add excess.
        tier = 0 if line_count == 1 else 1
        return (tier, -_effective_loss(alert))

    ranked = sorted(alerts, key=_sort_key)
    covered_by_line: dict[str, float] = {}
    unlinked_seen: set[tuple[str, str]] = set()
    total_inr = 0.0

    for alert in ranked:
        exposure = _effective_loss(alert)
        if exposure <= 0.0:
            continue
        lines = sorted(set(alert.business_impact.affected_production_lines))
        if not lines:
            key = (alert.prediction.entity_id, alert.prediction.disruption_type.value)
            if key not in unlinked_seen:
                unlinked_seen.add(key)
                total_inr += exposure
            continue

        covered_sum = sum(covered_by_line.get(line_id, 0.0) for line_id in lines)
        incremental = max(0.0, exposure - covered_sum)
        if incremental <= 0.0:
            continue

        total_inr += incremental
        if len(lines) == 1:
            line_id = lines[0]
            covered_by_line[line_id] = max(covered_by_line.get(line_id, 0.0), exposure)
        else:
            share = incremental / len(lines)
            for line_id in lines:
                covered_by_line[line_id] = covered_by_line.get(line_id, 0.0) + share

    return round(total_inr, 2)
