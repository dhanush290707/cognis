"""Comprehensive unit and edge-case tests for Decision Engine Phase 1.

Covers:
- NetworkX dependency graph construction, namespacing, serialization, and
  duplicate/missing-entity safety.
- Cascading traversal from machines, materials, shifts, and quality processes
  to production lines and customer orders.
- Business impact calculations for machine failures, machine anomalies,
  material shortages, workforce shortages, and quality deviations.
- Sequential priority-based order scheduling (avoiding capacity double-counting)
  and deadline/penalty semantics.
- Financial impact formulas, INR consistency, and ``expected_financial_loss``
  rules.
- Edge cases: zero production capacity, zero inventory consumption,
  replenishment arriving before stockout, depleted stock, and missing entities.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.services.orchestrator import build_mock_snapshot
from decision_engine.config import DecisionEngineConfig
from decision_engine.dependency_graph import (
    NODE_TYPE_LINE,
    NODE_TYPE_MACHINE,
    NODE_TYPE_MATERIAL,
    NODE_TYPE_ORDER,
    NODE_TYPE_QUALITY,
    NODE_TYPE_SHIFT,
    build_dependency_graph,
    get_affected_customer_orders,
    get_affected_production_lines,
    get_dependency_path,
    get_downstream_dependencies,
    make_node_id,
    resolve_entity_node,
    serialize_dependency_graph,
)
from decision_engine.impact import (
    calculate_business_impact,
    calculate_business_impact_details,
)
from shared.enums import (
    DisruptionType,
    MachineStatus,
    OrderPriority,
    RiskLevel,
)
from shared.schemas import (
    BusinessImpact,
    CustomerOrder,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)


def _base_time() -> datetime:
    return datetime(2026, 12, 14, 7, 30, 0, tzinfo=timezone.utc)


def _make_prediction(
    entity_id: str,
    disruption_type: DisruptionType,
    *,
    probability: float | None = None,
    anomaly_score: float | None = None,
    risk_level: RiskLevel = RiskLevel.HIGH,
) -> PredictionResult:
    return PredictionResult(
        entity_id=entity_id,
        disruption_type=disruption_type,
        probability=probability,
        anomaly_score=anomaly_score,
        prediction_window_minutes=60,
        risk_level=risk_level,
        contributing_factors=["Test fixture prediction"],
        timestamp=_base_time(),
    )


# ---------------------------------------------------------------------------
# Task 1: Dependency Graph Tests
# ---------------------------------------------------------------------------


def test_valid_graph_construction_and_serialization():
    """Verify typed nodes, directed edges, and JSON-serializable visualization output."""
    snapshot = build_mock_snapshot()
    graph = build_dependency_graph(snapshot)

    # 3 lines + 9 machines + 3 materials + 3 shifts + 3 quality + 5 orders = 26 nodes
    assert graph.number_of_nodes() == 26
    # 9 (M->L) + 3 (Mat->L) + 3 (Shift->L) + 3 (Qual->L) + 5 (L->Ord) = 23 edges
    assert graph.number_of_edges() == 23

    node_types = {attrs["node_type"] for _, attrs in graph.nodes(data=True)}
    assert node_types == {
        NODE_TYPE_MACHINE,
        NODE_TYPE_LINE,
        NODE_TYPE_MATERIAL,
        NODE_TYPE_SHIFT,
        NODE_TYPE_QUALITY,
        NODE_TYPE_ORDER,
    }

    # Verify namespacing resolves LINE-A collision between line and quality nodes
    line_node = resolve_entity_node(graph, "LINE-A")
    quality_node = resolve_entity_node(
        graph, "LINE-A", DisruptionType.QUALITY_DEVIATION
    )
    assert line_node == make_node_id(NODE_TYPE_LINE, "LINE-A")
    assert quality_node == make_node_id(NODE_TYPE_QUALITY, "LINE-A")
    assert line_node != quality_node

    serialized = serialize_dependency_graph(graph)
    assert len(serialized["nodes"]) == 26
    assert len(serialized["edges"]) == 23
    # Must serialize cleanly to JSON without datetime/Enum TypeErrors
    json_payload = json.dumps(serialized)
    assert "LINE-A" in json_payload


def test_machine_material_workforce_order_traversals():
    """Verify dependency traversal across all entity types to lines and orders."""
    snapshot = build_mock_snapshot()
    graph = build_dependency_graph(snapshot)

    # Machine -> Line -> Orders
    assert get_affected_production_lines(
        graph, "M-A2", disruption_type=DisruptionType.MACHINE_FAILURE
    ) == ["LINE-A"]
    assert get_affected_customer_orders(
        graph, "M-A2", disruption_type=DisruptionType.MACHINE_FAILURE
    ) == ["ORD-101", "ORD-102"]

    # Material -> Line -> Orders
    assert get_affected_production_lines(
        graph, "MAT-POLYMER", disruption_type=DisruptionType.MATERIAL_SHORTAGE
    ) == ["LINE-B"]
    assert get_affected_customer_orders(
        graph, "MAT-POLYMER", disruption_type=DisruptionType.MATERIAL_SHORTAGE
    ) == ["ORD-103", "ORD-104"]

    # Workforce -> Line -> Orders
    assert get_affected_production_lines(
        graph, "SHIFT-AFTERNOON", disruption_type=DisruptionType.WORKFORCE_SHORTAGE
    ) == ["LINE-B"]
    assert get_affected_customer_orders(
        graph, "SHIFT-AFTERNOON", disruption_type=DisruptionType.WORKFORCE_SHORTAGE
    ) == ["ORD-103", "ORD-104"]

    # Quality -> Line -> Orders
    assert get_affected_production_lines(
        graph, "LINE-C", disruption_type=DisruptionType.QUALITY_DEVIATION
    ) == ["LINE-C"]
    assert get_affected_customer_orders(
        graph, "LINE-C", disruption_type=DisruptionType.QUALITY_DEVIATION
    ) == ["ORD-105"]

    downstream = get_downstream_dependencies(graph, "M-A2")
    assert downstream == ["line:LINE-A", "order:ORD-101", "order:ORD-102"]
    assert get_dependency_path(graph, "M-A2") == [
        "M-A2",
        "LINE-A",
        "ORD-101",
        "ORD-102",
    ]


def test_graph_handles_duplicate_relationships_and_missing_entities():
    """Ensure duplicate records deduplicate cleanly and missing entities do not raise."""
    snapshot = build_mock_snapshot()
    # Add duplicate machine, inventory, workforce, quality, and an orphan machine
    snapshot.machine_readings.append(snapshot.machine_readings[0].model_copy())
    snapshot.inventory.append(snapshot.inventory[0].model_copy())
    snapshot.workforce.append(snapshot.workforce[0].model_copy())
    snapshot.quality.append(
        snapshot.quality[0].model_copy(
            update={"timestamp": snapshot.timestamp + timedelta(minutes=5), "defect_rate": 0.09}
        )
    )
    snapshot.machine_readings.append(
        MachineReading(
            machine_id="M-ORPHAN",
            production_line_id="LINE-MISSING",
            timestamp=snapshot.timestamp,
            temperature_c=70.0,
            vibration_mm_s=2.0,
            operating_hours=100.0,
            hours_since_maintenance=10.0,
            cycle_time_seconds=20.0,
            machine_status=MachineStatus.OPERATIONAL,
        )
    )

    graph = build_dependency_graph(snapshot)

    assert graph.nodes[make_node_id(NODE_TYPE_QUALITY, "LINE-A")]["defect_rate"] == pytest.approx(0.09)
    assert resolve_entity_node(graph, "DOES-NOT-EXIST") is None
    assert get_downstream_dependencies(graph, "DOES-NOT-EXIST") == []
    assert get_affected_production_lines(graph, "DOES-NOT-EXIST") == []
    assert get_affected_customer_orders(graph, "DOES-NOT-EXIST") == []
    assert get_affected_production_lines(graph, "M-ORPHAN") == []


# ---------------------------------------------------------------------------
# Task 2, 3, 4: Disruption Impact & Financial Calculation Tests
# ---------------------------------------------------------------------------


def test_machine_failure_impact_proportional_vs_full_stop():
    """Verify proportional machine dependency vs configurable full_stop mode."""
    snapshot = build_mock_snapshot()
    pred = _make_prediction(
        "M-A2",
        DisruptionType.MACHINE_FAILURE,
        probability=0.84,
        anomaly_score=-0.12,
        risk_level=RiskLevel.CRITICAL,
    )

    # Default proportional mode: 3 machines on LINE-A -> 1/3 capacity share
    # repair_duration=3.0h -> equiv_downtime=1.0h, units_lost=96.0
    # ORD-101 baseline 5.0h, post 6.0h <= deadline 6.0h -> no penalty
    # downtime_cost = 85000 * 1.0 = 85000.0
    prop_impact = calculate_business_impact(pred, snapshot)
    assert isinstance(prop_impact, BusinessImpact)
    assert prop_impact.affected_production_lines == ["LINE-A"]
    assert prop_impact.affected_customer_orders == ["ORD-101", "ORD-102"]
    assert prop_impact.estimated_downtime_hours == pytest.approx(1.0, abs=1e-4)
    assert prop_impact.estimated_units_lost == pytest.approx(96.0, abs=1e-2)
    assert prop_impact.estimated_financial_loss == pytest.approx(85000.0, abs=1e-2)
    assert prop_impact.expected_financial_loss == pytest.approx(85000.0 * 0.84, abs=1e-2)

    # Full-stop mode: 100% of LINE-A halted for 3.0h -> equiv_downtime=3.0h
    # ORD-101 post completion = 3.0 + 5.0 = 8.0h > 6.0h -> penalty 150000
    # ORD-102 post completion = 8.0 + 3.33h = 11.33h <= 12.0h -> affected, NOT delayed!
    full_cfg = DecisionEngineConfig(machine_line_impact_mode="full_stop")
    full_details = calculate_business_impact_details(pred, snapshot, config=full_cfg)
    full_impact = full_details.business_impact
    assert full_impact.estimated_downtime_hours == pytest.approx(3.0, abs=1e-4)
    assert full_impact.estimated_units_lost == pytest.approx(288.0, abs=1e-2)
    assert full_details.downtime_cost_inr == pytest.approx(255000.0, abs=1e-2)
    assert full_details.order_penalty_cost_inr == pytest.approx(150000.0, abs=1e-2)
    assert full_impact.estimated_financial_loss == pytest.approx(405000.0, abs=1e-2)
    assert full_impact.expected_financial_loss == pytest.approx(405000.0 * 0.84, abs=1e-2)

    by_order = {o.order_id: o for o in full_details.order_impacts}
    assert by_order["ORD-101"].newly_delayed is True
    assert by_order["ORD-102"].newly_delayed is False
    assert by_order["ORD-102"].delay_added_hours == pytest.approx(3.0, abs=1e-3)


def test_machine_anomaly_impact_warning_only_and_no_expected_loss():
    """Verify anomaly-only predictions incur inspection-level loss and expected_loss=None."""
    snapshot = build_mock_snapshot()

    # Case 1: Pure Isolation Forest output (probability=None, anomaly_score=-0.12)
    if_only = _make_prediction(
        "M-A2",
        DisruptionType.MACHINE_FAILURE,
        probability=None,
        anomaly_score=-0.12,
        risk_level=RiskLevel.HIGH,
    )
    # Case 2: Consolidated pipeline output where RF is below threshold (0.18 < 0.35)
    consolidated_anom = _make_prediction(
        "M-A2",
        DisruptionType.MACHINE_FAILURE,
        probability=0.18,
        anomaly_score=-0.12,
        risk_level=RiskLevel.HIGH,
    )
    failure_pred = _make_prediction(
        "M-A2",
        DisruptionType.MACHINE_FAILURE,
        probability=0.84,
        anomaly_score=-0.12,
        risk_level=RiskLevel.CRITICAL,
    )

    anom_impact_1 = calculate_business_impact(if_only, snapshot)
    anom_impact_2 = calculate_business_impact(consolidated_anom, snapshot)
    failure_impact = calculate_business_impact(failure_pred, snapshot)

    for impact in (anom_impact_1, anom_impact_2):
        # 0.5h * (1/3) * 0.5 = 0.0833h
        assert impact.estimated_downtime_hours == pytest.approx(0.5 / 6.0, abs=1e-4)
        assert impact.estimated_units_lost == pytest.approx(96.0 * (0.5 / 6.0), abs=1e-2)
        assert impact.expected_financial_loss is None
        assert impact.estimated_financial_loss < failure_impact.estimated_financial_loss


def test_material_shortage_impact_and_replenishment_timing():
    """Verify stockout gap calculation, order delay propagation, and early restock."""
    snapshot = build_mock_snapshot()
    # MAT-POLYMER on LINE-B: avail=210, cons=140 -> stockout=1.5h, eta=4.0h -> gap=2.5h
    # LINE-B: actual=84/h, downtime_cost=68000/h -> 2.5*84=210 units, 170000 INR downtime
    # ORD-103: remaining=510, baseline=6.07h (on time vs 8.0h), post=8.57h > 8.0h -> +95000 penalty
    # ORD-104: remaining=220, baseline=8.69h, post=11.19h <= 18.0h -> on time
    pred = _make_prediction(
        "MAT-POLYMER",
        DisruptionType.MATERIAL_SHORTAGE,
        probability=None,
        risk_level=RiskLevel.HIGH,
    )
    details = calculate_business_impact_details(pred, snapshot)
    impact = details.business_impact

    assert impact.affected_production_lines == ["LINE-B"]
    assert impact.affected_customer_orders == ["ORD-103", "ORD-104"]
    assert impact.estimated_downtime_hours == pytest.approx(2.5, abs=1e-4)
    assert impact.estimated_units_lost == pytest.approx(210.0, abs=1e-2)
    assert details.downtime_cost_inr == pytest.approx(170000.0, abs=1e-2)
    assert details.order_penalty_cost_inr == pytest.approx(95000.0, abs=1e-2)
    assert impact.estimated_financial_loss == pytest.approx(265000.0, abs=1e-2)
    assert impact.expected_financial_loss is None

    # MAT-STEEL on LINE-A: avail=640, cons=120 -> stockout=5.33h > eta=3.5h -> no supply gap
    steel_pred = _make_prediction(
        "MAT-STEEL",
        DisruptionType.MATERIAL_SHORTAGE,
        probability=None,
        risk_level=RiskLevel.LOW,
    )
    steel_impact = calculate_business_impact(steel_pred, snapshot)
    assert steel_impact.affected_production_lines == ["LINE-A"]
    assert steel_impact.estimated_downtime_hours == 0.0
    assert steel_impact.estimated_units_lost == 0.0
    assert steel_impact.estimated_financial_loss == 0.0
    assert steel_impact.expected_financial_loss is None


def test_workforce_shortage_impact_single_and_multiline_shift():
    """Verify workforce deficit, capacity reduction, and multi-line shift summation."""
    snapshot = build_mock_snapshot()
    # SHIFT-AFTERNOON on LINE-B: 10/12 available -> deficit=2, reduction=1/6
    # horizon=8.0h -> equiv_downtime=1.3333h, units_lost=112.0, downtime_cost=90666.67
    # ORD-103: rem=510 -> during 8h at 70/h produces 560 -> finishes at 510/70 = 7.2857h <= 8.0h (no penalty)
    wf_pred = _make_prediction(
        "SHIFT-AFTERNOON",
        DisruptionType.WORKFORCE_SHORTAGE,
        probability=None,
        risk_level=RiskLevel.MEDIUM,
    )
    details = calculate_business_impact_details(wf_pred, snapshot)
    impact = details.business_impact

    assert impact.affected_production_lines == ["LINE-B"]
    assert impact.estimated_downtime_hours == pytest.approx(8.0 / 6.0, abs=1e-4)
    assert impact.estimated_units_lost == pytest.approx(84.0 * (8.0 / 6.0), abs=1e-2)
    assert impact.estimated_financial_loss == pytest.approx(68000.0 * (8.0 / 6.0), abs=1e-2)
    assert impact.expected_financial_loss is None
    assert details.disruption_metrics["LINE-B"]["worker_deficit"] == 2
    assert details.disruption_metrics["LINE-B"]["workforce_availability_ratio"] == pytest.approx(
        10.0 / 12.0, abs=1e-4
    )

    # Add SHIFT-AFTERNOON staffing to LINE-C as well (like data_engine simulator)
    snapshot.workforce.append(
        WorkforceStatus(
            shift_id="SHIFT-AFTERNOON",
            production_line_id="LINE-C",
            required_workers=10,
            available_workers=8,
        )
    )
    multi_impact = calculate_business_impact(wf_pred, snapshot)
    assert set(multi_impact.affected_production_lines) == {"LINE-B", "LINE-C"}
    # LINE-C: 20% reduction * 8h = 1.6h equiv downtime
    expected_hours = (8.0 / 6.0) + 1.6
    assert multi_impact.estimated_downtime_hours == pytest.approx(expected_hours, abs=1e-4)
    assert multi_impact.expected_financial_loss is None


def test_quality_deviation_impact_and_threshold_alignment():
    """Verify excess defect rate, additional rejected units, and rework/scrap cost."""
    snapshot = build_mock_snapshot()
    # LINE-B defect_rate=0.0688, threshold=0.03 -> excess=0.0388
    # horizon=4.0h, actual=84/h -> gross=336 -> rejected=13.0368 -> equiv_downtime=0.1552h
    q_pred = _make_prediction(
        "LINE-B",
        DisruptionType.QUALITY_DEVIATION,
        probability=None,
        risk_level=RiskLevel.HIGH,
    )
    details = calculate_business_impact_details(q_pred, snapshot)
    impact = details.business_impact

    excess = 0.0688 - 0.03
    expected_rejected = 84.0 * 4.0 * excess
    expected_equiv_dt = 4.0 * excess
    expected_downtime_inr = 68000.0 * expected_equiv_dt
    expected_rework_inr = expected_rejected * 300.0

    assert impact.affected_production_lines == ["LINE-B"]
    assert impact.estimated_downtime_hours == pytest.approx(expected_equiv_dt, abs=1e-4)
    assert impact.estimated_units_lost == pytest.approx(expected_rejected, abs=1e-2)
    assert details.downtime_cost_inr == pytest.approx(expected_downtime_inr, abs=1e-2)
    assert details.rework_scrap_cost_inr == pytest.approx(expected_rework_inr, abs=1e-2)
    assert impact.estimated_financial_loss == pytest.approx(
        expected_downtime_inr + expected_rework_inr, abs=1e-2
    )
    assert impact.expected_financial_loss is None

    # LINE-A defect_rate=0.03 (at acceptable threshold) -> zero excess loss
    q_ok = _make_prediction(
        "LINE-A",
        DisruptionType.QUALITY_DEVIATION,
        probability=None,
        risk_level=RiskLevel.LOW,
    )
    ok_impact = calculate_business_impact(q_ok, snapshot)
    assert ok_impact.estimated_downtime_hours == 0.0
    assert ok_impact.estimated_units_lost == 0.0
    assert ok_impact.estimated_financial_loss == 0.0


def test_order_scheduling_avoids_double_counting_capacity_and_preexisting_delays():
    """Verify sequential priority scheduling and penalty semantics for shared lines."""
    t0 = _base_time()
    snapshot = PlantSnapshot(
        timestamp=t0,
        machine_readings=[
            MachineReading(
                machine_id="M-1",
                production_line_id="LINE-1",
                timestamp=t0,
                temperature_c=95.0,
                vibration_mm_s=7.0,
                operating_hours=1000.0,
                hours_since_maintenance=400.0,
                cycle_time_seconds=36.0,
                machine_status=MachineStatus.CRITICAL,
            )
        ],
        inventory=[],
        workforce=[],
        quality=[],
        production_lines=[
            ProductionLine(
                production_line_id="LINE-1",
                name="Single Machine Line",
                target_units_per_hour=100.0,
                actual_units_per_hour=100.0,
                cost_per_downtime_hour=50000.0,
            )
        ],
        customer_orders=[
            # Order A: CRITICAL, 200 units (2h), deadline +3h -> on-time baseline (2h <= 3h),
            # becomes late after 3h outage (5h > 3h) -> penalty 100,000
            CustomerOrder(
                order_id="ORD-A",
                production_line_id="LINE-1",
                quantity=200,
                remaining_quantity=200,
                delivery_deadline=t0 + timedelta(hours=3),
                priority=OrderPriority.CRITICAL,
                delay_penalty=100000.0,
            ),
            # Order B: HIGH, 200 units -> queued after A (baseline 4h vs deadline 6h),
            # post 7h > 6h -> penalty 60,000
            CustomerOrder(
                order_id="ORD-B",
                production_line_id="LINE-1",
                quantity=200,
                remaining_quantity=200,
                delivery_deadline=t0 + timedelta(hours=6),
                priority=OrderPriority.HIGH,
                delay_penalty=60000.0,
            ),
            # Order C: LOW, 100 units -> already late in baseline (5h > 4h),
            # should NOT newly attribute pre-existing flat late penalty to this disruption
            CustomerOrder(
                order_id="ORD-C",
                production_line_id="LINE-1",
                quantity=100,
                remaining_quantity=100,
                delivery_deadline=t0 + timedelta(hours=4),
                priority=OrderPriority.LOW,
                delay_penalty=40000.0,
            ),
            # Order D: already fulfilled (remaining_quantity=0) -> ignored
            CustomerOrder(
                order_id="ORD-D",
                production_line_id="LINE-1",
                quantity=100,
                remaining_quantity=0,
                delivery_deadline=t0 + timedelta(hours=1),
                priority=OrderPriority.CRITICAL,
                delay_penalty=90000.0,
            ),
        ],
    )
    pred = _make_prediction("M-1", DisruptionType.MACHINE_FAILURE, probability=0.5)
    details = calculate_business_impact_details(pred, snapshot)
    by_id = {o.order_id: o for o in details.order_impacts}

    assert set(details.business_impact.affected_customer_orders) == {"ORD-A", "ORD-B", "ORD-C"}
    assert by_id["ORD-A"].newly_delayed is True
    assert by_id["ORD-B"].newly_delayed is True
    assert by_id["ORD-C"].newly_delayed is False
    assert details.order_penalty_cost_inr == pytest.approx(160000.0, abs=1e-2)
    # 3h downtime * 50000 + 160000 penalty = 310000
    assert details.business_impact.estimated_financial_loss == pytest.approx(310000.0, abs=1e-2)
    assert details.business_impact.expected_financial_loss == pytest.approx(155000.0, abs=1e-2)


# ---------------------------------------------------------------------------
# Edge Cases & Expected Financial Loss Rules
# ---------------------------------------------------------------------------


def test_zero_production_capacity_edge_case():
    """Zero actual_units_per_hour must never raise ZeroDivisionError or fabricate lost units."""
    snapshot = build_mock_snapshot()
    snapshot.production_lines[0] = snapshot.production_lines[0].model_copy(
        update={"actual_units_per_hour": 0.0}
    )

    for pred in [
        _make_prediction("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.8),
        _make_prediction("MAT-STEEL", DisruptionType.MATERIAL_SHORTAGE),
        _make_prediction("SHIFT-MORNING", DisruptionType.WORKFORCE_SHORTAGE),
        _make_prediction("LINE-A", DisruptionType.QUALITY_DEVIATION),
    ]:
        impact = calculate_business_impact(pred, snapshot)
        assert impact.estimated_units_lost == 0.0
        assert impact.estimated_downtime_hours == 0.0
        assert impact.estimated_financial_loss == 0.0


def test_zero_inventory_consumption_and_depleted_inventory():
    """Handle zero consumption with available stock vs depleted inventory safely."""
    snapshot = build_mock_snapshot()
    # Zero consumption + positive stock -> no stockout
    snapshot.inventory[0] = InventoryStatus(
        material_id="MAT-STEEL",
        production_line_id="LINE-A",
        available_quantity=500.0,
        hourly_consumption=0.0,
        replenishment_eta_hours=3.5,
        minimum_stock_level=400.0,
    )
    # Zero consumption + depleted stock -> supply gap equals replenishment_eta_hours
    snapshot.inventory[1] = InventoryStatus(
        material_id="MAT-POLYMER",
        production_line_id="LINE-B",
        available_quantity=0.0,
        hourly_consumption=0.0,
        replenishment_eta_hours=2.0,
        minimum_stock_level=350.0,
    )

    steel_impact = calculate_business_impact(
        _make_prediction("MAT-STEEL", DisruptionType.MATERIAL_SHORTAGE), snapshot
    )
    assert steel_impact.estimated_downtime_hours == 0.0
    assert steel_impact.estimated_units_lost == 0.0
    assert steel_impact.estimated_financial_loss == 0.0

    polymer_impact = calculate_business_impact(
        _make_prediction("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE), snapshot
    )
    assert polymer_impact.estimated_downtime_hours == pytest.approx(2.0, abs=1e-4)
    assert polymer_impact.estimated_units_lost == pytest.approx(168.0, abs=1e-2)
    assert polymer_impact.expected_financial_loss is None


def test_missing_affected_entity_and_expected_loss_guard():
    """Missing entities return zeroed BusinessImpact; deterministic risks keep expected_loss=None."""
    snapshot = build_mock_snapshot()

    missing = calculate_business_impact(
        _make_prediction("NON-EXISTENT", DisruptionType.MACHINE_FAILURE, probability=0.9),
        snapshot,
    )
    assert missing.affected_production_lines == []
    assert missing.affected_customer_orders == []
    assert missing.estimated_downtime_hours == 0.0
    assert missing.estimated_units_lost == 0.0
    assert missing.estimated_financial_loss == 0.0
    assert missing.expected_financial_loss is None

    # Even if a caller erroneously attaches a probability to a deterministic
    # operational risk, expected_financial_loss MUST remain None.
    for op_type, entity in [
        (DisruptionType.MATERIAL_SHORTAGE, "MAT-POLYMER"),
        (DisruptionType.WORKFORCE_SHORTAGE, "SHIFT-AFTERNOON"),
        (DisruptionType.QUALITY_DEVIATION, "LINE-B"),
    ]:
        pred_with_prob = _make_prediction(entity, op_type, probability=0.75)
        impact = calculate_business_impact(pred_with_prob, snapshot)
        assert impact.expected_financial_loss is None
