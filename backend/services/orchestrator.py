"""Backend orchestration pipeline and clearly labelled mock scaffold state.

Owned by: Member 4 — Backend.

Pipeline responsibility when USE_MOCK_DATA=false:
1. Retrieve the plant snapshot (Data Engine).
2. Run ML predictions and anomaly detection (AI Engine).
3. Calculate cascading business impact (Decision Engine).
4. Generate and compare feasible interventions (Decision Engine).
5. Generate LLM explanations for selected alerts (AI Engine).
6. Return structured, prioritized disruption alerts.
"""

from datetime import datetime, timedelta, timezone

from shared.enums import (
    AlertStatus,
    DisruptionType,
    MachineStatus,
    OrderPriority,
    RiskLevel,
    ScenarioType,
)
from shared.schemas import (
    AIRecommendation,
    BusinessImpact,
    CustomerOrder,
    DashboardKPIs,
    DisruptionAlert,
    Intervention,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)

MOCK_DATA_SOURCE_LABEL = "mock_scaffold_data"


def analyze_plant(snapshot: PlantSnapshot) -> list[DisruptionAlert]:
    """Run the full real-time plant analysis pipeline on a PlantSnapshot.

    Planned orchestration flow:
    1. Call ``ai_engine.pipeline.run_ai_pipeline(snapshot)`` for Random Forest
       failure probabilities and Isolation Forest anomaly scores.
    2. Call ``decision_engine.pipeline.evaluate_disruptions(predictions, snapshot)``
       to build dependency impact, what-if interventions, and risk ranking.
    3. Select high-priority alerts and call ``ai_engine.llm.generate_recommendation(...)``
       when NVIDIA API credentials are configured.
    4. Persist alerts to SQLite and return prioritized ``DisruptionAlert`` list.

    Args:
        snapshot: Current operational snapshot of the manufacturing plant.

    Returns:
        Prioritized list of DisruptionAlert objects produced by real engines.

    Raises:
        NotImplementedError: Until Members 1, 2, 3, and 4 complete integration.
    """
    # TODO (Member 4): Wire data_engine, ai_engine, and decision_engine here.
    # Never silently substitute mock predictions when real inference fails.
    raise NotImplementedError(
        "TODO (Member 4): Implement analyze_plant(snapshot) orchestration in backend/services/orchestrator.py."
    )


# ---------------------------------------------------------------------------
# Clearly labelled scaffold mock data (ONLY used when USE_MOCK_DATA=true)
# ---------------------------------------------------------------------------

_MOCK_ALERT_STATUS_OVERRIDES: dict[str, AlertStatus] = {}


def build_mock_snapshot() -> PlantSnapshot:
    """Construct a deterministic mock PlantSnapshot matching the 3-line/9-machine spec."""
    now = datetime(2026, 12, 14, 7, 30, 0, tzinfo=timezone.utc)

    machines = [
        MachineReading(
            machine_id="M-A1",
            production_line_id="LINE-A",
            timestamp=now,
            temperature_c=71.4,
            vibration_mm_s=2.1,
            operating_hours=1420.0,
            hours_since_maintenance=110.0,
            cycle_time_seconds=18.2,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-A2",
            production_line_id="LINE-A",
            timestamp=now,
            temperature_c=92.8,
            vibration_mm_s=6.9,
            operating_hours=2890.0,
            hours_since_maintenance=465.0,
            cycle_time_seconds=24.6,
            machine_status=MachineStatus.CRITICAL,
        ),
        MachineReading(
            machine_id="M-A3",
            production_line_id="LINE-A",
            timestamp=now,
            temperature_c=74.0,
            vibration_mm_s=2.4,
            operating_hours=1650.0,
            hours_since_maintenance=140.0,
            cycle_time_seconds=18.5,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-B1",
            production_line_id="LINE-B",
            timestamp=now,
            temperature_c=69.5,
            vibration_mm_s=1.9,
            operating_hours=1120.0,
            hours_since_maintenance=80.0,
            cycle_time_seconds=21.0,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-B2",
            production_line_id="LINE-B",
            timestamp=now,
            temperature_c=81.2,
            vibration_mm_s=4.3,
            operating_hours=2210.0,
            hours_since_maintenance=310.0,
            cycle_time_seconds=22.9,
            machine_status=MachineStatus.DEGRADED,
        ),
        MachineReading(
            machine_id="M-B3",
            production_line_id="LINE-B",
            timestamp=now,
            temperature_c=70.1,
            vibration_mm_s=2.0,
            operating_hours=980.0,
            hours_since_maintenance=65.0,
            cycle_time_seconds=20.8,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-C1",
            production_line_id="LINE-C",
            timestamp=now,
            temperature_c=68.2,
            vibration_mm_s=1.7,
            operating_hours=890.0,
            hours_since_maintenance=50.0,
            cycle_time_seconds=15.4,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-C2",
            production_line_id="LINE-C",
            timestamp=now,
            temperature_c=72.0,
            vibration_mm_s=2.2,
            operating_hours=1310.0,
            hours_since_maintenance=125.0,
            cycle_time_seconds=15.9,
            machine_status=MachineStatus.OPERATIONAL,
        ),
        MachineReading(
            machine_id="M-C3",
            production_line_id="LINE-C",
            timestamp=now,
            temperature_c=70.6,
            vibration_mm_s=2.0,
            operating_hours=1190.0,
            hours_since_maintenance=95.0,
            cycle_time_seconds=15.6,
            machine_status=MachineStatus.OPERATIONAL,
        ),
    ]

    inventory = [
        InventoryStatus(
            material_id="MAT-STEEL",
            production_line_id="LINE-A",
            available_quantity=640.0,
            hourly_consumption=120.0,
            replenishment_eta_hours=3.5,
            minimum_stock_level=400.0,
        ),
        InventoryStatus(
            material_id="MAT-POLYMER",
            production_line_id="LINE-B",
            available_quantity=210.0,
            hourly_consumption=140.0,
            replenishment_eta_hours=4.0,
            minimum_stock_level=350.0,
        ),
        InventoryStatus(
            material_id="MAT-ELECTRONICS",
            production_line_id="LINE-C",
            available_quantity=980.0,
            hourly_consumption=95.0,
            replenishment_eta_hours=2.0,
            minimum_stock_level=300.0,
        ),
    ]

    workforce = [
        WorkforceStatus(
            shift_id="SHIFT-MORNING",
            production_line_id="LINE-A",
            required_workers=14,
            available_workers=14,
        ),
        WorkforceStatus(
            shift_id="SHIFT-AFTERNOON",
            production_line_id="LINE-B",
            required_workers=12,
            available_workers=10,
        ),
        WorkforceStatus(
            shift_id="SHIFT-NIGHT",
            production_line_id="LINE-C",
            required_workers=10,
            available_workers=10,
        ),
    ]

    quality = [
        QualityReading(
            production_line_id="LINE-A",
            timestamp=now,
            inspected_units=200,
            rejected_units=6,
            defect_rate=0.03,
        ),
        QualityReading(
            production_line_id="LINE-B",
            timestamp=now,
            inspected_units=160,
            rejected_units=11,
            defect_rate=0.0688,
        ),
        QualityReading(
            production_line_id="LINE-C",
            timestamp=now,
            inspected_units=240,
            rejected_units=4,
            defect_rate=0.0167,
        ),
    ]

    production_lines = [
        ProductionLine(
            production_line_id="LINE-A",
            name="Precision Stamping Line A",
            target_units_per_hour=120.0,
            actual_units_per_hour=96.0,
            cost_per_downtime_hour=85000.0,
        ),
        ProductionLine(
            production_line_id="LINE-B",
            name="Polymer Molding Line B",
            target_units_per_hour=100.0,
            actual_units_per_hour=84.0,
            cost_per_downtime_hour=68000.0,
        ),
        ProductionLine(
            production_line_id="LINE-C",
            name="Final Electronics Assembly Line C",
            target_units_per_hour=140.0,
            actual_units_per_hour=138.0,
            cost_per_downtime_hour=110000.0,
        ),
    ]

    customer_orders = [
        CustomerOrder(
            order_id="ORD-101",
            production_line_id="LINE-A",
            quantity=1200,
            remaining_quantity=480,
            delivery_deadline=now + timedelta(hours=6),
            priority=OrderPriority.CRITICAL,
            delay_penalty=150000.0,
        ),
        CustomerOrder(
            order_id="ORD-102",
            production_line_id="LINE-A",
            quantity=800,
            remaining_quantity=320,
            delivery_deadline=now + timedelta(hours=12),
            priority=OrderPriority.HIGH,
            delay_penalty=75000.0,
        ),
        CustomerOrder(
            order_id="ORD-103",
            production_line_id="LINE-B",
            quantity=900,
            remaining_quantity=510,
            delivery_deadline=now + timedelta(hours=8),
            priority=OrderPriority.HIGH,
            delay_penalty=95000.0,
        ),
        CustomerOrder(
            order_id="ORD-104",
            production_line_id="LINE-B",
            quantity=600,
            remaining_quantity=220,
            delivery_deadline=now + timedelta(hours=18),
            priority=OrderPriority.MEDIUM,
            delay_penalty=40000.0,
        ),
        CustomerOrder(
            order_id="ORD-105",
            production_line_id="LINE-C",
            quantity=1500,
            remaining_quantity=600,
            delivery_deadline=now + timedelta(hours=10),
            priority=OrderPriority.CRITICAL,
            delay_penalty=180000.0,
        ),
    ]

    return PlantSnapshot(
        timestamp=now,
        machine_readings=machines,
        inventory=inventory,
        workforce=workforce,
        quality=quality,
        production_lines=production_lines,
        customer_orders=customer_orders,
    )


def build_mock_alerts() -> list[DisruptionAlert]:
    """Construct clearly labelled mock DisruptionAlert records for frontend prototyping."""
    now = datetime(2026, 12, 14, 7, 30, 0, tzinfo=timezone.utc)

    alert_1 = DisruptionAlert(
        alert_id="ALT-MOCK-001",
        prediction=PredictionResult(
            entity_id="M-A2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.84,
            anomaly_score=0.79,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=[
                "MOCK_SCAFFOLD: Spindle temperature 92.8°C exceeds nominal range",
                "MOCK_SCAFFOLD: RMS vibration 6.9 mm/s elevated",
                "MOCK_SCAFFOLD: 465 hours since last preventive maintenance",
            ],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=["LINE-A", "LINE-C"],
            affected_customer_orders=["ORD-101", "ORD-105"],
            estimated_downtime_hours=3.5,
            estimated_units_lost=420.0,
            estimated_financial_loss=447500.0,
            expected_financial_loss=375900.0,
        ),
        interventions=[
            Intervention(
                intervention_id="INT-MOCK-001",
                title="Immediate Preventive Bearing Swap & Reroute",
                description="Pause M-A2 for 45-minute bearing replacement and temporarily route priority batch to M-A3.",
                intervention_cost=48000.0,
                estimated_residual_loss=72000.0,
                estimated_total_cost=120000.0,
                estimated_savings=255900.0,
                estimated_delay_minutes=45,
                feasible=True,
                feasibility_reason="Maintenance crew and spare bearing kit available on SHIFT-MORNING.",
            ),
            Intervention(
                intervention_id="INT-MOCK-002",
                title="Throttle Line A Speed by 25%",
                description="Reduce feed speed on M-A2 to extend remaining runtime until shift handover.",
                intervention_cost=12000.0,
                estimated_residual_loss=185000.0,
                estimated_total_cost=197000.0,
                estimated_savings=178900.0,
                estimated_delay_minutes=95,
                feasible=True,
                feasibility_reason="No additional spares required; reduces throughput on ORD-101.",
            ),
        ],
        recommendation=AIRecommendation(
            summary="[MOCK SCAFFOLD] High probability of M-A2 spindle failure within 60 minutes threatening ORD-101 and downstream Line C assembly.",
            likely_root_causes=[
                "Bearing wear after 465 operating hours without lubrication cycle",
                "Elevated thermal load under peak stamping cadence",
            ],
            recommended_intervention_id="INT-MOCK-001",
            reasoning="Immediate 45-minute maintenance swap avoids a 3.5-hour unscheduled stoppage and saves an estimated ₹2,55,900.",
            urgency=RiskLevel.CRITICAL,
            suggested_department="Predictive Maintenance & Line A Operations",
        ),
        status=_MOCK_ALERT_STATUS_OVERRIDES.get("ALT-MOCK-001", AlertStatus.OPEN),
        created_at=now,
    )

    alert_2 = DisruptionAlert(
        alert_id="ALT-MOCK-002",
        prediction=PredictionResult(
            entity_id="MAT-POLYMER",
            disruption_type=DisruptionType.MATERIAL_SHORTAGE,
            probability=0.72,
            anomaly_score=0.61,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=[
                "MOCK_SCAFFOLD: Polymer stock 210 kg covers ~1.5h vs 4.0h replenishment ETA",
                "MOCK_SCAFFOLD: Stock below safety minimum (350 kg)",
            ],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=["LINE-B"],
            affected_customer_orders=["ORD-103"],
            estimated_downtime_hours=2.5,
            estimated_units_lost=250.0,
            estimated_financial_loss=265000.0,
            expected_financial_loss=190800.0,
        ),
        interventions=[
            Intervention(
                intervention_id="INT-MOCK-003",
                title="Expedite Local Buffer Transfer from Warehouse B",
                description="Transfer 300 kg emergency polymer reserve and re-sequence ORD-104 behind ORD-103.",
                intervention_cost=28000.0,
                estimated_residual_loss=32000.0,
                estimated_total_cost=60000.0,
                estimated_savings=130800.0,
                estimated_delay_minutes=20,
                feasible=True,
                feasibility_reason="300 kg reserve confirmed available in regional buffer stock.",
            )
        ],
        recommendation=None,
        status=_MOCK_ALERT_STATUS_OVERRIDES.get("ALT-MOCK-002", AlertStatus.OPEN),
        created_at=now,
    )

    return [alert_1, alert_2]


def build_mock_kpis(snapshot: PlantSnapshot, alerts: list[DisruptionAlert]) -> DashboardKPIs:
    """Compute summary KPI cards from mock snapshot and alerts."""
    total_target = sum(line.target_units_per_hour for line in snapshot.production_lines)
    total_actual = sum(line.actual_units_per_hour for line in snapshot.production_lines)
    oee_approx = round((total_actual / total_target) * 100.0, 1) if total_target > 0 else 0.0
    open_alerts = [a for a in alerts if a.status in (AlertStatus.OPEN, AlertStatus.ACKNOWLEDGED)]
    critical_machines = sum(
        1
        for m in snapshot.machine_readings
        if m.machine_status in (MachineStatus.CRITICAL, MachineStatus.DOWN)
    )
    total_expected_loss = sum(
        a.business_impact.expected_financial_loss or a.business_impact.estimated_financial_loss
        for a in open_alerts
    )
    return DashboardKPIs(
        overall_oee_percent=oee_approx,
        active_alerts_count=len(open_alerts),
        critical_machines_count=critical_machines,
        total_expected_loss_inr=round(total_expected_loss, 2),
    )


def approve_mock_intervention(alert_id: str) -> AlertStatus:
    """Record simulated approval state in memory for mock scaffold endpoints."""
    _MOCK_ALERT_STATUS_OVERRIDES[alert_id] = AlertStatus.APPROVED
    return AlertStatus.APPROVED


def build_mock_scenario_response(
    scenario_type: ScenarioType,
    entity_id: str,
    severity: float,
) -> tuple[PlantSnapshot, list[DisruptionAlert]]:
    """Return a clearly labelled mock scenario injection result."""
    snapshot = build_mock_snapshot()
    alerts = build_mock_alerts()
    now = datetime.now(timezone.utc)

    disruption_map = {
        ScenarioType.MACHINE_DEGRADATION: DisruptionType.MACHINE_FAILURE,
        ScenarioType.MATERIAL_SHORTAGE: DisruptionType.MATERIAL_SHORTAGE,
        ScenarioType.WORKFORCE_SHORTAGE: DisruptionType.WORKFORCE_SHORTAGE,
        ScenarioType.QUALITY_DEVIATION: DisruptionType.QUALITY_DEVIATION,
    }

    injected_alert = DisruptionAlert(
        alert_id=f"ALT-MOCK-SCENARIO-{entity_id}",
        prediction=PredictionResult(
            entity_id=entity_id,
            disruption_type=disruption_map[scenario_type],
            probability=round(min(0.95, max(0.5, severity)), 2),
            anomaly_score=round(min(0.95, severity * 0.9), 2),
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL if severity >= 0.75 else RiskLevel.HIGH,
            contributing_factors=[
                f"MOCK_SCAFFOLD: Simulated {scenario_type.value} injected on {entity_id}"
            ],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=["LINE-A"],
            affected_customer_orders=["ORD-101"],
            estimated_downtime_hours=2.0,
            estimated_units_lost=240.0,
            estimated_financial_loss=245000.0,
            expected_financial_loss=round(245000.0 * min(0.95, max(0.5, severity)), 2),
        ),
        interventions=alerts[0].interventions,
        recommendation=None,
        status=AlertStatus.OPEN,
        created_at=now,
    )
    return snapshot, [injected_alert, *alerts]
