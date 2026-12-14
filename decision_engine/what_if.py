"""What-if intervention simulation, feasibility evaluation, and deterministic ranking.

Generates and evaluates candidate mitigation interventions across all five
cognis disruption categories:
- Machine failure (RF-predicted or confirmed)
- Machine anomaly (Isolation Forest warning signal)
- Material shortage
- Workforce shortage
- Quality deviation

All interventions are simulated advisory recommendations requiring human
approval. Nothing in this module mutates the supplied ``PlantSnapshot`` or
issues commands to real industrial equipment.

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace

import networkx as nx

from decision_engine.config import DEFAULT_DECISION_CONFIG, DecisionEngineConfig
from decision_engine.dependency_graph import (
    NODE_TYPE_LINE,
    build_dependency_graph,
    get_affected_production_lines,
    make_node_id,
    resolve_entity_node,
)
from decision_engine.impact import (
    _is_anomaly_only_prediction,
    _simulate_line_order_impacts,
    calculate_business_impact_details,
)
from shared.enums import DisruptionType, MachineStatus, RiskLevel
from shared.schemas import (
    BusinessImpact,
    CustomerOrder,
    Intervention,
    MachineReading,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)


def _stable_intervention_id(category_code: str, entity_id: str, action_slug: str) -> str:
    """Create a deterministic, human-readable intervention ID."""
    sanitized = re.sub(r"[^A-Z0-9]+", "-", entity_id.upper()).strip("-") or "UNKNOWN"
    return f"INT-{category_code}-{sanitized}-{action_slug}"


def _build_intervention(
    *,
    intervention_id: str,
    title: str,
    description: str,
    intervention_cost: float,
    estimated_residual_loss: float,
    baseline_financial_loss: float,
    estimated_delay_minutes: int,
    feasible: bool,
    feasibility_reason: str,
) -> Intervention:
    """Assemble an Intervention enforcing canonical cost and savings identities."""
    cost = round(max(0.0, float(intervention_cost)), 2)
    residual = round(max(0.0, float(estimated_residual_loss)), 2)
    total = round(cost + residual, 2)
    # Do not clamp negative savings to zero.
    savings = round(float(baseline_financial_loss) - total, 2)
    return Intervention(
        intervention_id=intervention_id,
        title=title,
        description=description,
        intervention_cost=cost,
        estimated_residual_loss=residual,
        estimated_total_cost=total,
        estimated_savings=savings,
        estimated_delay_minutes=max(0, int(estimated_delay_minutes)),
        feasible=feasible,
        feasibility_reason=feasibility_reason,
    )


def rank_interventions(interventions: list[Intervention]) -> list[Intervention]:
    """Rank interventions by feasibility, total cost, residual loss, delay, and savings."""
    return sorted(
        interventions,
        key=lambda item: (
            0 if item.feasible else 1,
            item.estimated_total_cost,
            item.estimated_residual_loss,
            item.estimated_delay_minutes,
            -item.estimated_savings,
            item.intervention_id,
        ),
    )


def select_best_intervention(interventions: list[Intervention]) -> Intervention | None:
    """Return the lowest-cost feasible intervention, or None if none are feasible."""
    for item in rank_interventions(interventions):
        if item.feasible:
            return item
    return None


def _line_orders(snapshot: PlantSnapshot, line_id: str) -> list[CustomerOrder]:
    return [o for o in snapshot.customer_orders if o.production_line_id == line_id]


def _line_staffing_ok(
    snapshot: PlantSnapshot,
    line_id: str,
    min_ratio: float,
) -> tuple[bool, str]:
    shifts = [w for w in snapshot.workforce if w.production_line_id == line_id]
    if not shifts:
        return True, "No shift constraint records on line; maintenance crew availability assumed under prototype config."
    best_ratio = 0.0
    best_shift = shifts[0]
    for wf in shifts:
        ratio = 1.0 if wf.required_workers <= 0 else wf.available_workers / wf.required_workers
        if ratio >= best_ratio:
            best_ratio = ratio
            best_shift = wf
    if best_shift.available_workers <= 0 or best_ratio < min_ratio:
        return (
            False,
            f"Insufficient staffing on {line_id} ({best_shift.shift_id}: "
            f"{best_shift.available_workers}/{best_shift.required_workers} workers available).",
        )
    return (
        True,
        f"Crew available on {best_shift.shift_id} ({best_shift.available_workers}/{best_shift.required_workers} workers).",
    )


def _evaluate_line_segments_loss(
    *,
    line: ProductionLine,
    orders: list[CustomerOrder],
    snapshot: PlantSnapshot,
    equiv_downtime_hours: float,
    rate_segments: list[tuple[float, float]],
    extra_rework_scrap_inr: float = 0.0,
) -> tuple[float, int]:
    """Compute residual INR loss (downtime + penalties + rework) and delay minutes."""
    downtime_cost = max(0.0, float(line.cost_per_downtime_hour)) * max(0.0, equiv_downtime_hours)
    order_impacts = _simulate_line_order_impacts(
        orders,
        line,
        snapshot.timestamp,
        rate_segments,
    )
    penalty_cost = sum(o.penalty_applied_inr for o in order_impacts)
    total_residual = downtime_cost + penalty_cost + max(0.0, extra_rework_scrap_inr)
    delay_minutes = int(round(max(0.0, equiv_downtime_hours) * 60.0))
    return total_residual, delay_minutes


# ---------------------------------------------------------------------------
# Category 1: Machine Failure
# ---------------------------------------------------------------------------


def _simulate_machine_failure(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    config: DecisionEngineConfig,
    graph: nx.DiGraph | None = None,
) -> list[Intervention]:
    entity_id = prediction.entity_id
    baseline_loss = float(impact.estimated_financial_loss)

    machine: MachineReading | None = next(
        (m for m in snapshot.machine_readings if m.machine_id == entity_id), None
    )
    line: ProductionLine | None = (
        next(
            (l for l in snapshot.production_lines if l.production_line_id == machine.production_line_id),
            None,
        )
        if machine is not None
        else None
    )

    if machine is None or line is None:
        reason = f"Machine '{entity_id}' or its parent production line is missing from snapshot."
        return [
            _build_intervention(
                intervention_id=_stable_intervention_id("MF", entity_id, "PREVENTIVE-MAINT"),
                title="Schedule Preventive Maintenance",
                description=f"Pause {entity_id} for planned preventive maintenance.",
                intervention_cost=config.pm_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MF", entity_id, "REDUCE-LOAD"),
                title="Reduce Machine Operating Load",
                description=f"Throttle operating load on {entity_id}.",
                intervention_cost=config.load_reduction_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MF", entity_id, "REALLOCATE"),
                title="Reallocate Production to Compatible Machine",
                description=f"Reroute batch load away from {entity_id}.",
                intervention_cost=config.reallocation_setup_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MF", entity_id, "NO-ACTION"),
                title="Continue Operations Without Intervention",
                description=f"Continue operating {entity_id} without mitigation (baseline).",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=False,
                feasibility_reason=reason,
            ),
        ]

    graph = graph if graph is not None else build_dependency_graph(snapshot, config=config)
    machine_node = resolve_entity_node(graph, entity_id, DisruptionType.MACHINE_FAILURE)
    line_node = make_node_id(NODE_TYPE_LINE, line.production_line_id)
    edge_data = (
        graph.get_edge_data(machine_node, line_node) or {}
        if machine_node is not None
        else {}
    )
    capacity_share = min(
        1.0,
        max(0.0, float(edge_data.get("capacity_share", config.default_machine_capacity_share))),
    )
    machines_on_line = int(edge_data.get("machines_on_line", 1))
    actual_rate = max(0.0, float(line.actual_units_per_hour))
    orders = _line_orders(snapshot, line.production_line_id)

    # 1. Schedule preventive maintenance (reuse Phase 1 with shorter planned duration)
    pm_cfg = replace(config, machine_repair_duration_hours=config.pm_duration_hours)
    pm_details = calculate_business_impact_details(prediction, snapshot, config=pm_cfg, graph=graph)
    staff_ok, staff_msg = _line_staffing_ok(
        snapshot, line.production_line_id, config.pm_min_staffing_ratio
    )
    if machine.machine_status == MachineStatus.DOWN:
        pm_feasible = False
        pm_reason = f"Machine {entity_id} is already DOWN; corrective repair required rather than preventive maintenance."
    elif actual_rate <= 0.0:
        pm_feasible = False
        pm_reason = f"{line.production_line_id} has zero active throughput; preventive pause yields no active output recovery."
    elif not staff_ok:
        pm_feasible = False
        pm_reason = staff_msg
    else:
        pm_feasible = True
        pm_reason = f"{staff_msg} Planned {int(config.pm_duration_hours * 60)}-min swap avoids unscheduled breakdown."

    pm_intervention = _build_intervention(
        intervention_id=_stable_intervention_id("MF", entity_id, "PREVENTIVE-MAINT"),
        title="Schedule Preventive Maintenance",
        description=(
            f"Pause {entity_id} for a {int(config.pm_duration_hours * 60)}-minute planned bearing/component "
            f"maintenance swap on {line.production_line_id} (requires supervisor approval)."
        ),
        intervention_cost=config.pm_cost_inr,
        estimated_residual_loss=pm_details.business_impact.estimated_financial_loss,
        baseline_financial_loss=baseline_loss,
        estimated_delay_minutes=int(round(pm_details.business_impact.estimated_downtime_hours * 60)),
        feasible=pm_feasible,
        feasibility_reason=pm_reason,
    )

    # 2. Reduce machine operating load
    throttle_reduction = capacity_share * config.load_reduction_throttle_fraction
    throttle_equiv_dt = (
        config.load_reduction_duration_hours * throttle_reduction if actual_rate > 0.0 else 0.0
    )
    throttle_segments = (
        [(config.load_reduction_duration_hours, actual_rate * (1.0 - throttle_reduction))]
        if actual_rate > 0.0
        else []
    )
    throttle_sched_loss, throttle_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=throttle_equiv_dt,
        rate_segments=throttle_segments,
    )
    # Throttling mitigates wear but retains a configurable residual failure exposure.
    throttle_residual = throttle_sched_loss + (baseline_loss * config.load_reduction_residual_risk_factor)
    if machine.machine_status in (MachineStatus.DOWN, MachineStatus.MAINTENANCE):
        load_feasible = False
        load_reason = f"Machine {entity_id} is {machine.machine_status.value}; cannot throttle inactive equipment."
    elif actual_rate <= 0.0:
        load_feasible = False
        load_reason = f"{line.production_line_id} has zero active production capacity."
    else:
        load_feasible = True
        load_reason = (
            f"Machine {entity_id} is {machine.machine_status.value}; reducing load by "
            f"{config.load_reduction_throttle_fraction:.0%} preserves partial output pending maintenance."
        )

    load_intervention = _build_intervention(
        intervention_id=_stable_intervention_id("MF", entity_id, "REDUCE-LOAD"),
        title="Reduce Machine Operating Load",
        description=(
            f"Throttle {entity_id} feed/spindle load by {config.load_reduction_throttle_fraction:.0%} "
            f"for {config.load_reduction_duration_hours:.1f}h to limit thermal/vibration stress."
        ),
        intervention_cost=config.load_reduction_cost_inr,
        estimated_residual_loss=throttle_residual,
        baseline_financial_loss=baseline_loss,
        estimated_delay_minutes=throttle_delay_min,
        feasible=load_feasible,
        feasibility_reason=load_reason,
    )

    # 3. Reallocate production to compatible operational machine / spare capacity on line
    compatible_machines = [
        m.machine_id
        for m in snapshot.machine_readings
        if m.production_line_id == line.production_line_id
        and m.machine_id != entity_id
        and m.machine_status == MachineStatus.OPERATIONAL
    ]
    spare_capacity = max(0.0, float(line.target_units_per_hour) - actual_rate)
    machine_load = actual_rate / max(1, machines_on_line)
    min_required_spare = machine_load * config.reallocation_min_spare_coverage_ratio
    covered_load = min(machine_load, spare_capacity) if compatible_machines else 0.0
    uncovered_ratio = (
        max(0.0, (machine_load - covered_load) / actual_rate) if actual_rate > 0.0 else 0.0
    )

    changeover_h = config.reallocation_changeover_hours
    remaining_repair_h = max(0.0, config.machine_repair_duration_hours - changeover_h)
    realloc_equiv_dt = (
        (changeover_h * capacity_share) + (remaining_repair_h * uncovered_ratio)
        if actual_rate > 0.0
        else 0.0
    )
    realloc_segments = (
        [
            (changeover_h, actual_rate * (1.0 - capacity_share)),
            (remaining_repair_h, actual_rate * (1.0 - uncovered_ratio)),
        ]
        if actual_rate > 0.0
        else []
    )
    realloc_residual, realloc_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=realloc_equiv_dt,
        rate_segments=realloc_segments,
    )

    if actual_rate <= 0.0:
        realloc_feasible = False
        realloc_reason = f"{line.production_line_id} has zero active production capacity to reallocate."
    elif not compatible_machines:
        realloc_feasible = False
        realloc_reason = (
            f"No other OPERATIONAL compatible machines available on {line.production_line_id}; "
            "cross-line tooling compatibility is not verified in snapshot."
        )
    elif spare_capacity < min_required_spare:
        realloc_feasible = False
        realloc_reason = (
            f"Insufficient spare capacity on {line.production_line_id} ({spare_capacity:.1f} units/h spare "
            f"< {min_required_spare:.1f} units/h minimum required to absorb {entity_id} load)."
        )
    else:
        realloc_feasible = True
        realloc_reason = (
            f"Operational peer machine(s) ({', '.join(compatible_machines)}) and {spare_capacity:.1f} units/h "
            f"spare capacity on {line.production_line_id} can absorb {covered_load:.1f} units/h "
            "(subject to tooling compatibility check)."
        )

    realloc_intervention = _build_intervention(
        intervention_id=_stable_intervention_id("MF", entity_id, "REALLOCATE"),
        title="Reallocate Production to Compatible Machine",
        description=(
            f"Shift priority batch load from {entity_id} to spare capacity on {line.production_line_id} "
            f"({', '.join(compatible_machines) if compatible_machines else 'none'}) during repair."
        ),
        intervention_cost=config.reallocation_setup_cost_inr,
        estimated_residual_loss=realloc_residual,
        baseline_financial_loss=baseline_loss,
        estimated_delay_minutes=realloc_delay_min,
        feasible=realloc_feasible,
        feasibility_reason=realloc_reason,
    )

    # 4. Continue without intervention (baseline)
    no_action_feasible = prediction.risk_level != RiskLevel.CRITICAL
    no_action_reason = (
        "Not acceptable for automated recommendation on CRITICAL machine failure risk; "
        "continuing without mitigation requires explicit human engineering sign-off."
        if not no_action_feasible
        else f"Baseline no-action reference for {prediction.risk_level.value} risk with ongoing telemetry watch."
    )
    no_action_intervention = _build_intervention(
        intervention_id=_stable_intervention_id("MF", entity_id, "NO-ACTION"),
        title="Continue Operations Without Intervention",
        description=f"Maintain current operation on {entity_id} without mitigation (baseline reference).",
        intervention_cost=0.0,
        estimated_residual_loss=baseline_loss,
        baseline_financial_loss=baseline_loss,
        estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
        feasible=no_action_feasible,
        feasibility_reason=no_action_reason,
    )

    return rank_interventions(
        [pm_intervention, load_intervention, realloc_intervention, no_action_intervention]
    )


# ---------------------------------------------------------------------------
# Category 2: Machine Anomaly
# ---------------------------------------------------------------------------


def _simulate_machine_anomaly(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    config: DecisionEngineConfig,
) -> list[Intervention]:
    entity_id = prediction.entity_id
    baseline_loss = float(impact.estimated_financial_loss)

    machine = next((m for m in snapshot.machine_readings if m.machine_id == entity_id), None)
    line = (
        next(
            (l for l in snapshot.production_lines if l.production_line_id == machine.production_line_id),
            None,
        )
        if machine is not None
        else None
    )

    if machine is None or line is None:
        reason = f"Machine '{entity_id}' or its parent production line is missing from snapshot."
        return [
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "INSPECTION"),
                title="Schedule Diagnostic Inspection",
                description=f"Inspect {entity_id} telemetry anomaly.",
                intervention_cost=config.anomaly_inspection_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "INCREASE-MONITORING"),
                title="Increase Telemetry Monitoring Frequency",
                description=f"Increase sensor polling frequency on {entity_id}.",
                intervention_cost=config.anomaly_monitoring_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "REDUCE-LOAD"),
                title="Reduce Load Pending Human Assessment",
                description=f"Reduce {entity_id} load pending inspection.",
                intervention_cost=config.anomaly_throttle_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "MONITOR-ONLY"),
                title="Continue Operations with Standard Monitoring",
                description=f"Continue operating {entity_id} with standard monitoring.",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=False,
                feasibility_reason=reason,
            ),
        ]

    actual_rate = max(0.0, float(line.actual_units_per_hour))
    staff_ok, staff_msg = _line_staffing_ok(snapshot, line.production_line_id, 0.25)

    # 1. Schedule diagnostic inspection
    insp_feasible = machine.machine_status != MachineStatus.MAINTENANCE and staff_ok and actual_rate > 0.0
    insp_reason = (
        f"Technician check feasible ({staff_msg}) to verify sensor/bearing health."
        if insp_feasible
        else (
            f"{line.production_line_id} has zero active throughput."
            if actual_rate <= 0.0
            else (staff_msg if not staff_ok else f"Machine {entity_id} is already in maintenance.")
        )
    )
    insp_residual = baseline_loss * config.anomaly_inspection_mitigation_factor
    insp_delay_min = int(round(impact.estimated_downtime_hours * 60))

    # 2. Increase monitoring frequency
    mon_feasible = actual_rate > 0.0 and machine.machine_status != MachineStatus.DOWN
    mon_reason = (
        f"Non-intrusive polling increase feasible on {entity_id} while line remains active."
        if mon_feasible
        else f"Cannot monitor active production on {entity_id} (status={machine.machine_status.value}, rate={actual_rate:.1f})."
    )
    mon_residual = baseline_loss * config.anomaly_monitoring_residual_factor

    # 3. Reduce operating load pending human assessment
    orders = _line_orders(snapshot, line.production_line_id)
    machines_on_line = max(
        1, sum(1 for m in snapshot.machine_readings if m.production_line_id == line.production_line_id)
    )
    share = 1.0 if config.machine_line_impact_mode == "full_stop" else 1.0 / machines_on_line
    red = share * config.anomaly_throttle_fraction
    throttle_dt = config.anomaly_throttle_duration_hours * red if actual_rate > 0.0 else 0.0
    throttle_loss, throttle_delay = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=throttle_dt,
        rate_segments=(
            [(config.anomaly_throttle_duration_hours, actual_rate * (1.0 - red))]
            if actual_rate > 0.0
            else []
        ),
    )
    throttle_residual = throttle_loss + (baseline_loss * config.anomaly_throttle_residual_factor)
    throttle_feasible = (
        actual_rate > 0.0
        and machine.machine_status not in (MachineStatus.DOWN, MachineStatus.MAINTENANCE)
    )
    throttle_reason = (
        f"Temporary {config.anomaly_throttle_fraction:.0%} load reduction feasible on {entity_id} pending human review."
        if throttle_feasible
        else f"Cannot throttle {entity_id} (status={machine.machine_status.value}, rate={actual_rate:.1f})."
    )

    # 4. Continue operations with standard monitoring
    baseline_feasible = prediction.risk_level not in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    baseline_reason = (
        f"Not acceptable for automated approval on {prediction.risk_level.value.upper()} anomaly warning; "
        "human engineering assessment required."
        if not baseline_feasible
        else "Low/medium anomaly warning allows continuing with standard monitoring."
    )

    return rank_interventions(
        [
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "INSPECTION"),
                title="Schedule Diagnostic Inspection",
                description=(
                    f"Schedule a {int(config.anomaly_inspection_duration_hours * 60)}-minute diagnostic "
                    f"inspection of {entity_id} to verify anomaly driver before failure occurs."
                ),
                intervention_cost=config.anomaly_inspection_cost_inr,
                estimated_residual_loss=insp_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=insp_delay_min,
                feasible=insp_feasible,
                feasibility_reason=insp_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "INCREASE-MONITORING"),
                title="Increase Telemetry Monitoring Frequency",
                description=(
                    f"Increase sensor polling and operator checks on {entity_id} with zero stoppage."
                ),
                intervention_cost=config.anomaly_monitoring_cost_inr,
                estimated_residual_loss=mon_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=mon_feasible,
                feasibility_reason=mon_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "REDUCE-LOAD"),
                title="Reduce Load Pending Human Assessment",
                description=(
                    f"De-rate {entity_id} by {config.anomaly_throttle_fraction:.0%} for "
                    f"{config.anomaly_throttle_duration_hours:.1f}h pending human engineer inspection."
                ),
                intervention_cost=config.anomaly_throttle_cost_inr,
                estimated_residual_loss=throttle_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=throttle_delay,
                feasible=throttle_feasible,
                feasibility_reason=throttle_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MA", entity_id, "MONITOR-ONLY"),
                title="Continue Operations with Standard Monitoring",
                description=f"Continue operating {entity_id} without intervention (baseline warning).",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=baseline_feasible,
                feasibility_reason=baseline_reason,
            ),
        ]
    )


# ---------------------------------------------------------------------------
# Category 3: Material Shortage
# ---------------------------------------------------------------------------


def _simulate_material_shortage(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    config: DecisionEngineConfig,
) -> list[Intervention]:
    entity_id = prediction.entity_id
    baseline_loss = float(impact.estimated_financial_loss)

    lines_by_id = {l.production_line_id: l for l in snapshot.production_lines}
    target_items = [
        item
        for item in snapshot.inventory
        if item.material_id == entity_id and item.production_line_id in lines_by_id
    ]

    if not target_items:
        reason = f"Material '{entity_id}' or dependent production line not found in snapshot."
        return [
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "EXPEDITE"),
                title="Expedite Material Replenishment",
                description=f"Expedite emergency delivery of {entity_id}.",
                intervention_cost=config.expedited_shipping_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "TRANSFER"),
                title="Transfer Compatible Material from Another Line",
                description=f"Transfer surplus {entity_id} from another line.",
                intervention_cost=config.material_transfer_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "THROTTLE"),
                title="Temporarily Reduce Production Consumption",
                description=f"Throttle line consumption of {entity_id}.",
                intervention_cost=config.material_throttle_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "NO-ACTION"),
                title="Continue with Existing Replenishment Schedule",
                description=f"Wait for scheduled {entity_id} delivery without intervention.",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=False,
                feasibility_reason=reason,
            ),
        ]

    target_line_ids = {item.production_line_id for item in target_items}
    has_active_line = any(lines_by_id[lid].actual_units_per_hour > 0.0 for lid in target_line_ids)

    # 1. Expedite replenishment (evaluate on copied PlantSnapshot via Phase 1)
    max_eta = max(item.replenishment_eta_hours for item in target_items)
    expedite_feasible = has_active_line and max_eta > config.expedite_min_eta_hours
    if expedite_feasible:
        exp_snapshot = snapshot.model_copy(deep=True)
        for inv in exp_snapshot.inventory:
            if inv.material_id == entity_id and inv.production_line_id in target_line_ids:
                inv.replenishment_eta_hours = round(
                    max(
                        config.expedite_min_eta_hours,
                        inv.replenishment_eta_hours * (1.0 - config.expedite_eta_reduction_factor),
                    ),
                    4,
                )
        exp_details = calculate_business_impact_details(prediction, exp_snapshot, config=config)
        exp_residual = exp_details.business_impact.estimated_financial_loss
        exp_delay_min = int(round(exp_details.business_impact.estimated_downtime_hours * 60))
        new_eta = max(
            inv.replenishment_eta_hours
            for inv in exp_snapshot.inventory
            if inv.material_id == entity_id
        )
        exp_reason = (
            f"Feasible under prototype express-logistics assumption: cuts replenishment ETA from "
            f"{max_eta:.1f}h to {new_eta:.1f}h (requires supplier dispatch confirmation)."
        )
    else:
        exp_residual = baseline_loss
        exp_delay_min = int(round(impact.estimated_downtime_hours * 60))
        exp_reason = (
            f"Dependent line(s) have zero active throughput."
            if not has_active_line
            else f"Current ETA ({max_eta:.1f}h) is already at/below expedited minimum ({config.expedite_min_eta_hours:.1f}h)."
        )

    # 2. Transfer compatible material (same material_id with surplus above safety & runway)
    shortage_items = [
        item
        for item in target_items
        if item.available_quantity <= 0.0
        or item.available_quantity <= item.minimum_stock_level
        or (item.hourly_consumption > 0.0 and item.replenishment_eta_hours > item.available_quantity / item.hourly_consumption)
    ]
    shortage_line_ids = {item.production_line_id for item in shortage_items}
    donor_items = [
        item
        for item in snapshot.inventory
        if item.material_id == entity_id
        and item.production_line_id not in shortage_line_ids
        and (
            item.available_quantity
            - max(item.minimum_stock_level, item.hourly_consumption * item.replenishment_eta_hours)
        )
        > 0.0
    ]
    total_donor_surplus = sum(
        max(
            0.0,
            item.available_quantity
            - max(item.minimum_stock_level, item.hourly_consumption * item.replenishment_eta_hours),
        )
        for item in donor_items
    )

    if has_active_line and shortage_line_ids and total_donor_surplus > 0.0:
        trans_snapshot = snapshot.model_copy(deep=True)
        surplus_remaining = total_donor_surplus
        for inv in trans_snapshot.inventory:
            if inv.material_id == entity_id and inv.production_line_id in shortage_line_ids:
                gap_units = max(
                    0.0,
                    (inv.replenishment_eta_hours * inv.hourly_consumption) - inv.available_quantity,
                )
                alloc = min(surplus_remaining, gap_units if gap_units > 0 else surplus_remaining)
                inv.available_quantity += alloc
                surplus_remaining -= alloc
        trans_details = calculate_business_impact_details(prediction, trans_snapshot, config=config)
        trans_residual = trans_details.business_impact.estimated_financial_loss
        trans_delay_min = int(
            round(
                (trans_details.business_impact.estimated_downtime_hours + config.material_transfer_setup_hours)
                * 60
            )
        )
        donor_lines = ", ".join(sorted({d.production_line_id for d in donor_items}))
        trans_feasible = True
        trans_reason = (
            f"Compatible {entity_id} surplus ({total_donor_surplus:.1f} units above safety minimum & runway) "
            f"available on {donor_lines}."
        )
    else:
        trans_residual = baseline_loss
        trans_delay_min = int(round(impact.estimated_downtime_hours * 60))
        trans_feasible = False
        trans_reason = (
            f"Dependent line(s) have zero active throughput."
            if not has_active_line
            else (
                f"No active stockout or safety-level shortfall on {entity_id} requiring transfer."
                if not shortage_line_ids
                else f"No compatible surplus inventory of {entity_id} available on other production lines "
                "(cross-material substitution is unsupported without specification)."
            )
        )

    # 3. Temporarily reduce production consumption
    can_throttle = has_active_line and any(
        item.available_quantity > 0.0 and item.hourly_consumption > 0.0 for item in target_items
    )
    throttle_residual = 0.0
    throttle_equiv_dt = 0.0
    if can_throttle:
        for item in target_items:
            line = lines_by_id[item.production_line_id]
            rate = max(0.0, float(line.actual_units_per_hour))
            if rate <= 0.0:
                continue
            if item.available_quantity <= 0.0 or item.hourly_consumption <= 0.0:
                gap = item.replenishment_eta_hours if item.available_quantity <= 0.0 else 0.0
                loss, _ = _evaluate_line_segments_loss(
                    line=line,
                    orders=_line_orders(snapshot, line.production_line_id),
                    snapshot=snapshot,
                    equiv_downtime_hours=gap,
                    rate_segments=[(gap, 0.0)] if gap > 0 else [],
                )
                throttle_residual += loss
                throttle_equiv_dt += gap
                continue

            throttled_cons = item.hourly_consumption * (1.0 - config.material_throttle_fraction)
            stretched_runway = item.available_quantity / throttled_cons
            eta = item.replenishment_eta_hours
            active_throttle_h = min(eta, stretched_runway)
            remaining_gap = max(0.0, eta - stretched_runway)
            equiv_dt = (active_throttle_h * config.material_throttle_fraction) + remaining_gap
            segments = [(active_throttle_h, rate * (1.0 - config.material_throttle_fraction))]
            if remaining_gap > 0.0:
                segments.append((remaining_gap, 0.0))
            loss, _ = _evaluate_line_segments_loss(
                line=line,
                orders=_line_orders(snapshot, line.production_line_id),
                snapshot=snapshot,
                equiv_downtime_hours=equiv_dt,
                rate_segments=segments,
            )
            throttle_residual += loss
            throttle_equiv_dt += equiv_dt
        throttle_delay_min = int(round(throttle_equiv_dt * 60))
        throttle_feasible = True
        throttle_reason = (
            f"Reducing consumption by {config.material_throttle_fraction:.0%} extends remaining inventory "
            "runway before replenishment."
        )
    else:
        throttle_residual = baseline_loss
        throttle_delay_min = int(round(impact.estimated_downtime_hours * 60))
        throttle_feasible = False
        throttle_reason = (
            f"Cannot throttle consumption on {entity_id}: inventory is depleted (0.0) or "
            "hourly consumption/line throughput is zero."
        )

    # 4. Continue with existing replenishment schedule
    no_action_feasible = prediction.risk_level != RiskLevel.CRITICAL
    no_action_reason = (
        "Not acceptable for automated approval on CRITICAL material stockout risk; "
        "active replenishment or consumption mitigation required."
        if not no_action_feasible
        else "Standard replenishment schedule retained under monitoring."
    )

    return rank_interventions(
        [
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "EXPEDITE"),
                title="Expedite Material Replenishment",
                description=(
                    f"Arrange expedited courier/air dispatch for {entity_id} to cut replenishment ETA by "
                    f"{config.expedite_eta_reduction_factor:.0%}."
                ),
                intervention_cost=config.expedited_shipping_cost_inr,
                estimated_residual_loss=exp_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=exp_delay_min,
                feasible=expedite_feasible,
                feasibility_reason=exp_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "TRANSFER"),
                title="Transfer Compatible Material from Another Line",
                description=(
                    f"Transfer compatible surplus stock of {entity_id} above safety minimum from donor line(s)."
                ),
                intervention_cost=config.material_transfer_cost_inr,
                estimated_residual_loss=trans_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=trans_delay_min,
                feasible=trans_feasible,
                feasibility_reason=trans_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "THROTTLE"),
                title="Temporarily Reduce Production Consumption",
                description=(
                    f"Slow dependent line speed by {config.material_throttle_fraction:.0%} to extend "
                    f"{entity_id} stock runway until restock."
                ),
                intervention_cost=config.material_throttle_cost_inr,
                estimated_residual_loss=throttle_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=throttle_delay_min,
                feasible=throttle_feasible,
                feasibility_reason=throttle_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("MS", entity_id, "NO-ACTION"),
                title="Continue with Existing Replenishment Schedule",
                description=f"Proceed with scheduled {entity_id} replenishment without intervention.",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=no_action_feasible,
                feasibility_reason=no_action_reason,
            ),
        ]
    )


# ---------------------------------------------------------------------------
# Category 4: Workforce Shortage
# ---------------------------------------------------------------------------


def _simulate_workforce_shortage(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    config: DecisionEngineConfig,
) -> list[Intervention]:
    entity_id = prediction.entity_id
    baseline_loss = float(impact.estimated_financial_loss)

    lines_by_id = {l.production_line_id: l for l in snapshot.production_lines}
    target_shifts = [
        wf
        for wf in snapshot.workforce
        if wf.shift_id == entity_id and wf.production_line_id in lines_by_id
    ]

    if not target_shifts:
        reason = f"Shift '{entity_id}' or assigned production line not found in snapshot."
        return [
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "REALLOCATE"),
                title="Reallocate Available Qualified Workers",
                description=f"Reallocate surplus workers to {entity_id}.",
                intervention_cost=config.workforce_reallocation_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "RESCHEDULE"),
                title="Reschedule Production Activities",
                description=f"Reschedule non-urgent activities off {entity_id}.",
                intervention_cost=config.workforce_reschedule_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "EXTRA-STAFF"),
                title="Request Additional Overtime Staffing",
                description=f"Call in standby workers for {entity_id}.",
                intervention_cost=config.extra_staff_cost_per_worker_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "REDUCE-TARGET"),
                title="Temporarily Reduce Production Targets",
                description=f"Align production targets with current headcount on {entity_id}.",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=False,
                feasibility_reason=reason,
            ),
        ]

    total_deficit = sum(max(0, wf.required_workers - wf.available_workers) for wf in target_shifts)
    has_active_line = any(lines_by_id[wf.production_line_id].actual_units_per_hour > 0.0 for wf in target_shifts)

    # 1. Reallocate available qualified workers from surplus shifts/idle lines
    surplus_entries: list[tuple[WorkforceStatus, int]] = []
    for wf in snapshot.workforce:
        if wf.shift_id == entity_id:
            continue
        donor_line = lines_by_id.get(wf.production_line_id)
        if donor_line is not None and donor_line.actual_units_per_hour <= 0.0 and wf.available_workers > 0:
            surplus_entries.append((wf, wf.available_workers))
        else:
            surplus = max(0, wf.available_workers - wf.required_workers)
            if surplus > 0:
                surplus_entries.append((wf, surplus))
    total_surplus = sum(s for _, s in surplus_entries)

    if has_active_line and total_deficit > 0 and total_surplus > 0:
        realloc_snapshot = snapshot.model_copy(deep=True)
        pool = total_surplus
        for wf in realloc_snapshot.workforce:
            if wf.shift_id == entity_id and wf.production_line_id in lines_by_id:
                need = max(0, wf.required_workers - wf.available_workers)
                assigned = min(pool, need)
                wf.available_workers += assigned
                pool -= assigned
        realloc_details = calculate_business_impact_details(prediction, realloc_snapshot, config=config)
        realloc_residual = realloc_details.business_impact.estimated_financial_loss
        realloc_delay_min = int(
            round(
                (
                    realloc_details.business_impact.estimated_downtime_hours
                    + config.workforce_reallocation_handover_hours
                )
                * 60
            )
        )
        donor_shifts = ", ".join(sorted({wf.shift_id for wf, _ in surplus_entries}))
        realloc_feasible = True
        realloc_reason = (
            f"{total_surplus} surplus worker(s) available from {donor_shifts} without inducing "
            "a secondary deficit (skill/certification compatibility requires shift lead sign-off)."
        )
    else:
        realloc_residual = baseline_loss
        realloc_delay_min = int(round(impact.estimated_downtime_hours * 60))
        realloc_feasible = False
        if not has_active_line:
            realloc_reason = "Assigned production line(s) have zero active throughput."
        elif total_deficit <= 0:
            realloc_reason = f"No worker deficit on {entity_id} requiring reallocation."
        else:
            realloc_reason = (
                "No surplus workers available on other shifts/idle lines without inducing a "
                "secondary staffing shortage (total surplus: 0)."
            )

    # 2. Reschedule production activities
    healthy_other_shifts = [
        wf
        for wf in snapshot.workforce
        if wf.shift_id != entity_id and wf.required_workers > 0 and wf.available_workers >= wf.required_workers
    ]
    resched_feasible = has_active_line and total_deficit > 0 and bool(healthy_other_shifts)
    resched_residual = 0.0
    resched_equiv_dt = 0.0
    horizon = config.workforce_assessment_horizon_hours
    for wf in target_shifts:
        line = lines_by_id[wf.production_line_id]
        rate = max(0.0, float(line.actual_units_per_hour))
        if rate <= 0.0 or wf.required_workers <= 0:
            continue
        base_red = max(0.0, 1.0 - min(1.0, wf.available_workers / wf.required_workers))
        eff_red = base_red * (1.0 - config.workforce_reschedule_recovery_factor)
        eq_dt = horizon * eff_red
        loss, _ = _evaluate_line_segments_loss(
            line=line,
            orders=_line_orders(snapshot, line.production_line_id),
            snapshot=snapshot,
            equiv_downtime_hours=eq_dt,
            rate_segments=[(horizon, rate * (1.0 - eff_red))] if eff_red > 0 else [],
        )
        resched_residual += loss
        resched_equiv_dt += eq_dt
    if resched_feasible:
        resched_delay_min = int(round(resched_equiv_dt * 60))
        resched_reason = (
            f"Fully staffed shift(s) ({', '.join(sorted({w.shift_id for w in healthy_other_shifts}))}) "
            "can absorb deferred non-urgent tasks so priority orders retain staffing."
        )
    else:
        resched_residual = baseline_loss
        resched_delay_min = int(round(impact.estimated_downtime_hours * 60))
        resched_reason = (
            "No fully staffed alternate shifts available to absorb rescheduled production activities."
            if has_active_line and total_deficit > 0
            else "No active capacity or staffing deficit requiring rescheduling."
        )

    # 3. Request additional staffing (overtime / standby pool)
    extra_workers_needed = total_deficit
    extra_feasible = (
        has_active_line
        and extra_workers_needed > 0
        and extra_workers_needed <= config.max_overtime_workers_available
    )
    extra_cost = config.extra_staff_cost_per_worker_inr * max(1, extra_workers_needed)
    mob_h = min(horizon, config.extra_staff_mobilization_hours)
    post_mob_h = max(0.0, horizon - mob_h)
    extra_residual = 0.0
    extra_equiv_dt = 0.0
    if extra_feasible:
        for wf in target_shifts:
            line = lines_by_id[wf.production_line_id]
            rate = max(0.0, float(line.actual_units_per_hour))
            if rate <= 0.0 or wf.required_workers <= 0:
                continue
            base_red = max(0.0, 1.0 - min(1.0, wf.available_workers / wf.required_workers))
            eq_dt = mob_h * base_red
            segments = [(mob_h, rate * (1.0 - base_red))]
            if post_mob_h > 0:
                segments.append((post_mob_h, rate))
            loss, _ = _evaluate_line_segments_loss(
                line=line,
                orders=_line_orders(snapshot, line.production_line_id),
                snapshot=snapshot,
                equiv_downtime_hours=eq_dt,
                rate_segments=segments,
            )
            extra_residual += loss
            extra_equiv_dt += eq_dt
        extra_delay_min = int(round(extra_equiv_dt * 60))
        extra_reason = (
            f"Call-in of {extra_workers_needed} standby/overtime worker(s) is within prototype pool "
            f"limit ({config.max_overtime_workers_available}); {mob_h:.1f}h mobilization assumed."
        )
    else:
        extra_residual = baseline_loss
        extra_delay_min = int(round(impact.estimated_downtime_hours * 60))
        if not has_active_line:
            extra_reason = "Assigned production line(s) have zero active throughput."
        elif extra_workers_needed <= 0:
            extra_reason = f"No staffing deficit on {entity_id}."
        else:
            extra_reason = (
                f"Worker deficit ({extra_workers_needed}) exceeds configurable standby overtime pool "
                f"limit of {config.max_overtime_workers_available} workers."
            )

    # 4. Temporarily reduce production targets (controlled baseline acceptance)
    reduce_target_feasible = prediction.risk_level != RiskLevel.CRITICAL
    reduce_target_reason = (
        "Not acceptable for automated recommendation on CRITICAL staffing shortage; "
        "requires human supervisor sign-off or active staffing action."
        if not reduce_target_feasible
        else "Controlled target reduction aligns output schedule with available headcount."
    )

    return rank_interventions(
        [
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "REALLOCATE"),
                title="Reallocate Available Qualified Workers",
                description=(
                    f"Reassign surplus qualified operators from other shifts/idle lines to {entity_id}."
                ),
                intervention_cost=config.workforce_reallocation_cost_inr,
                estimated_residual_loss=realloc_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=realloc_delay_min,
                feasible=realloc_feasible,
                feasibility_reason=realloc_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "RESCHEDULE"),
                title="Reschedule Production Activities",
                description=(
                    f"Re-sequence non-critical tasks off {entity_id} onto fully staffed shifts."
                ),
                intervention_cost=config.workforce_reschedule_cost_inr,
                estimated_residual_loss=resched_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=resched_delay_min,
                feasible=resched_feasible,
                feasibility_reason=resched_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "EXTRA-STAFF"),
                title="Request Additional Overtime Staffing",
                description=(
                    f"Mobilize {max(1, extra_workers_needed)} standby/overtime worker(s) for {entity_id} "
                    f"({mob_h:.1f}h mobilization lead time)."
                ),
                intervention_cost=extra_cost,
                estimated_residual_loss=extra_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=extra_delay_min,
                feasible=extra_feasible,
                feasibility_reason=extra_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("WS", entity_id, "REDUCE-TARGET"),
                title="Temporarily Reduce Production Targets",
                description=f"Accept reduced shift output matching available headcount on {entity_id}.",
                intervention_cost=0.0,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=int(round(impact.estimated_downtime_hours * 60)),
                feasible=reduce_target_feasible,
                feasibility_reason=reduce_target_reason,
            ),
        ]
    )


# ---------------------------------------------------------------------------
# Category 5: Quality Deviation
# ---------------------------------------------------------------------------


def _simulate_quality_deviation(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    config: DecisionEngineConfig,
) -> list[Intervention]:
    entity_id = prediction.entity_id
    baseline_loss = float(impact.estimated_financial_loss)

    line = next((l for l in snapshot.production_lines if l.production_line_id == entity_id), None)
    quality_readings = [q for q in snapshot.quality if q.production_line_id == entity_id]
    latest_quality: QualityReading | None = (
        max(quality_readings, key=lambda q: q.timestamp) if quality_readings else None
    )

    if line is None or latest_quality is None:
        reason = f"Production line '{entity_id}' or its quality inspection record is missing from snapshot."
        return [
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "INSPECT-ADJUST"),
                title="Schedule Process Inspection & Adjustment",
                description=f"Inspect and recalibrate {entity_id} process parameters.",
                intervention_cost=config.quality_inspection_adjustment_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "INCREASE-QC"),
                title="Increase Quality Inspection Frequency",
                description=f"Increase inline quality sampling frequency on {entity_id}.",
                intervention_cost=config.quality_sampling_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "REDUCE-SPEED"),
                title="Reduce Production Speed",
                description=f"Slow {entity_id} line speed to stabilize tolerances.",
                intervention_cost=config.quality_speed_change_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "SUSPEND-LINE"),
                title="Temporarily Suspend Production Pending Review",
                description=f"Halt {entity_id} pending QA engineering review.",
                intervention_cost=config.quality_suspension_admin_cost_inr,
                estimated_residual_loss=baseline_loss,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=0,
                feasible=False,
                feasibility_reason=reason,
            ),
        ]

    actual_rate = max(0.0, float(line.actual_units_per_hour))
    excess_defect = max(0.0, float(latest_quality.defect_rate) - config.quality_acceptable_defect_rate)
    horizon = config.quality_assessment_horizon_hours
    orders = _line_orders(snapshot, entity_id)
    staff_ok, staff_msg = _line_staffing_ok(snapshot, entity_id, 0.25)

    # 1. Process inspection and adjustment
    adj_h = min(horizon, config.quality_adjustment_downtime_hours)
    post_adj_h = max(0.0, horizon - adj_h)
    res_excess_adj = excess_defect * (1.0 - config.quality_adjustment_effectiveness)
    adj_rejected = actual_rate * post_adj_h * res_excess_adj
    adj_equiv_dt = adj_h + (post_adj_h * res_excess_adj)
    adj_rework_inr = adj_rejected * config.scrap_or_rework_cost_per_unit_inr
    adj_segments = [(adj_h, 0.0)]
    if post_adj_h > 0:
        adj_segments.append((post_adj_h, actual_rate * (1.0 - res_excess_adj)))
    adj_residual, adj_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=adj_equiv_dt if actual_rate > 0 else 0.0,
        rate_segments=adj_segments if actual_rate > 0 else [],
        extra_rework_scrap_inr=adj_rework_inr,
    )
    adj_feasible = actual_rate > 0.0 and excess_defect > 0.0 and staff_ok
    adj_reason = (
        f"Feasible ({staff_msg}) {int(adj_h * 60)}-min calibration pause cuts excess defect rate by "
        f"{config.quality_adjustment_effectiveness:.0%}."
        if adj_feasible
        else (
            staff_msg
            if not staff_ok
            else f"No active throughput ({actual_rate:.1f}/h) or defect exceedance ({excess_defect:.2%}) on {entity_id}."
        )
    )

    # 2. Increase quality inspection frequency (inline sorting, zero line pause)
    res_excess_qc = excess_defect * (1.0 - config.quality_sampling_effectiveness)
    qc_rejected = actual_rate * horizon * res_excess_qc
    qc_equiv_dt = horizon * res_excess_qc
    qc_rework_inr = qc_rejected * config.scrap_or_rework_cost_per_unit_inr
    qc_residual, qc_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=qc_equiv_dt if actual_rate > 0 else 0.0,
        rate_segments=[(horizon, actual_rate * (1.0 - res_excess_qc))] if actual_rate > 0 else [],
        extra_rework_scrap_inr=qc_rework_inr,
    )
    qc_feasible = actual_rate > 0.0 and excess_defect > 0.0
    qc_reason = (
        f"Inline sampling escalation feasible on {entity_id} without stopping production."
        if qc_feasible
        else f"No active throughput ({actual_rate:.1f}/h) or defect exceedance ({excess_defect:.2%}) on {entity_id}."
    )

    # 3. Reduce production speed
    speed_red = config.quality_speed_reduction_fraction
    res_excess_spd = excess_defect * (1.0 - config.quality_speed_defect_reduction_factor)
    effective_usable_fraction = (1.0 - speed_red) * (1.0 - res_excess_spd)
    spd_rejected = actual_rate * (1.0 - speed_red) * horizon * res_excess_spd
    spd_equiv_dt = horizon * (1.0 - effective_usable_fraction)
    spd_rework_inr = spd_rejected * config.scrap_or_rework_cost_per_unit_inr
    spd_residual, spd_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=spd_equiv_dt if actual_rate > 0 else 0.0,
        rate_segments=[(horizon, actual_rate * effective_usable_fraction)] if actual_rate > 0 else [],
        extra_rework_scrap_inr=spd_rework_inr,
    )
    spd_feasible = actual_rate > 0.0 and excess_defect > 0.0
    spd_reason = (
        f"Reducing {entity_id} line speed by {speed_red:.0%} is feasible and lowers excess defect rate by "
        f"{config.quality_speed_defect_reduction_factor:.0%}."
        if spd_feasible
        else f"No active throughput ({actual_rate:.1f}/h) or defect exceedance ({excess_defect:.2%}) on {entity_id}."
    )

    # 4. Temporarily suspend affected production process pending review
    susp_residual, susp_delay_min = _evaluate_line_segments_loss(
        line=line,
        orders=orders,
        snapshot=snapshot,
        equiv_downtime_hours=horizon if actual_rate > 0 else 0.0,
        rate_segments=[(horizon, 0.0)] if actual_rate > 0 else [],
        extra_rework_scrap_inr=0.0,
    )
    susp_feasible = actual_rate > 0.0
    susp_reason = (
        f"Full containment halt on {entity_id} for {horizon:.1f}h eliminates scrap risk pending QA review "
        "(high downtime cost)."
        if susp_feasible
        else f"{entity_id} already has zero active throughput."
    )

    return rank_interventions(
        [
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "INSPECT-ADJUST"),
                title="Schedule Process Inspection & Adjustment",
                description=(
                    f"Pause {entity_id} for {int(adj_h * 60)} minutes to inspect tooling and recalibrate process."
                ),
                intervention_cost=config.quality_inspection_adjustment_cost_inr,
                estimated_residual_loss=adj_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=adj_delay_min,
                feasible=adj_feasible,
                feasibility_reason=adj_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "INCREASE-QC"),
                title="Increase Quality Inspection Frequency",
                description=(
                    f"Increase inline QC sampling on {entity_id} to catch deviations earlier with zero line halt."
                ),
                intervention_cost=config.quality_sampling_cost_inr,
                estimated_residual_loss=qc_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=qc_delay_min,
                feasible=qc_feasible,
                feasibility_reason=qc_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "REDUCE-SPEED"),
                title="Reduce Production Speed",
                description=(
                    f"Reduce {entity_id} cadence by {speed_red:.0%} for {horizon:.1f}h to improve process stability."
                ),
                intervention_cost=config.quality_speed_change_cost_inr,
                estimated_residual_loss=spd_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=spd_delay_min,
                feasible=spd_feasible,
                feasibility_reason=spd_reason,
            ),
            _build_intervention(
                intervention_id=_stable_intervention_id("QD", entity_id, "SUSPEND-LINE"),
                title="Temporarily Suspend Production Pending Review",
                description=(
                    f"Halt {entity_id} for {horizon:.1f}h pending QA engineering root-cause sign-off."
                ),
                intervention_cost=config.quality_suspension_admin_cost_inr,
                estimated_residual_loss=susp_residual,
                baseline_financial_loss=baseline_loss,
                estimated_delay_minutes=susp_delay_min,
                feasible=susp_feasible,
                feasibility_reason=susp_reason,
            ),
        ]
    )


# ---------------------------------------------------------------------------
# Public Entrypoint
# ---------------------------------------------------------------------------


def simulate_interventions(
    prediction: PredictionResult,
    impact: BusinessImpact,
    snapshot: PlantSnapshot,
    *,
    config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG,
    graph: nx.DiGraph | None = None,
) -> list[Intervention]:
    """Generate, evaluate, and rank candidate mitigation interventions in INR.

    Preserves the original ``snapshot`` without mutation, evaluates feasibility
    using ``snapshot`` resource/capacity constraints, computes canonical total
    costs and net savings (allowing negative savings), and ranks alternatives
    deterministically.

    Args:
        prediction: Predicted disruption event.
        impact: Baseline unmitigated BusinessImpact.
        snapshot: Current plant operational snapshot.
        config: Optional DecisionEngineConfig overriding prototype assumptions.
        graph: Optional prebuilt NetworkX dependency graph for reuse.

    Returns:
        Deterministically ranked list of evaluated ``Intervention`` objects.
    """
    if prediction.disruption_type == DisruptionType.MACHINE_FAILURE:
        if _is_anomaly_only_prediction(prediction, config):
            return _simulate_machine_anomaly(prediction, impact, snapshot, config)
        return _simulate_machine_failure(prediction, impact, snapshot, config, graph=graph)

    if prediction.disruption_type == DisruptionType.MATERIAL_SHORTAGE:
        return _simulate_material_shortage(prediction, impact, snapshot, config)

    if prediction.disruption_type == DisruptionType.WORKFORCE_SHORTAGE:
        return _simulate_workforce_shortage(prediction, impact, snapshot, config)

    if prediction.disruption_type == DisruptionType.QUALITY_DEVIATION:
        return _simulate_quality_deviation(prediction, impact, snapshot, config)

    return []
