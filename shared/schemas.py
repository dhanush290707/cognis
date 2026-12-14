"""Shared Pydantic schemas and API contracts for Cognis.

All timestamps use ISO 8601 format (UTC recommended), all financial metrics use INR,
probabilities are bounded in [0.0, 1.0], and measurement units are explicitly documented.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from shared.constants import CURRENCY_CODE, DEFAULT_PREDICTION_WINDOW_MINUTES
from shared.enums import (
    AlertStatus,
    DisruptionType,
    MachineStatus,
    OrderPriority,
    RiskLevel,
    ScenarioType,
)


class MachineReading(BaseModel):
    """Point-in-time telemetry reading for a single machine."""

    machine_id: str = Field(..., description="Unique machine identifier (e.g., M-A1).")
    production_line_id: str = Field(..., description="Parent production line ID (e.g., LINE-A).")
    timestamp: datetime = Field(..., description="ISO 8601 UTC timestamp of reading.")
    temperature_c: float = Field(..., description="Machine operating temperature in degrees Celsius (°C).")
    vibration_mm_s: float = Field(..., ge=0.0, description="RMS vibration velocity in mm/s.")
    operating_hours: float = Field(..., ge=0.0, description="Cumulative operating hours (h).")
    hours_since_maintenance: float = Field(
        ..., ge=0.0, description="Elapsed operating hours since last maintenance (h)."
    )
    cycle_time_seconds: float = Field(..., gt=0.0, description="Current cycle time per unit in seconds (s).")
    machine_status: MachineStatus = Field(..., description="Current operational status of the machine.")


class InventoryStatus(BaseModel):
    """Inventory availability for a raw material allocated to a production line."""

    material_id: str = Field(..., description="Raw material category ID (e.g., MAT-STEEL).")
    production_line_id: str = Field(..., description="Consuming production line ID.")
    available_quantity: float = Field(..., ge=0.0, description="Current stock on hand (units or kg).")
    hourly_consumption: float = Field(..., ge=0.0, description="Consumption rate per hour (units/h or kg/h).")
    replenishment_eta_hours: float = Field(
        ..., ge=0.0, description="Estimated time until next replenishment arrives (hours)."
    )
    minimum_stock_level: float = Field(..., ge=0.0, description="Safety stock threshold (units or kg).")


class WorkforceStatus(BaseModel):
    """Shift staffing status for a production line."""

    shift_id: str = Field(..., description="Workforce shift identifier (e.g., SHIFT-MORNING).")
    production_line_id: str = Field(..., description="Assigned production line ID.")
    required_workers: int = Field(..., ge=0, description="Headcount required for full capacity (workers).")
    available_workers: int = Field(..., ge=0, description="Headcount currently available on shift (workers).")


class QualityReading(BaseModel):
    """Quality inspection summary for a production line."""

    production_line_id: str = Field(..., description="Inspected production line ID.")
    timestamp: datetime = Field(..., description="ISO 8601 UTC timestamp of inspection window.")
    inspected_units: int = Field(..., ge=0, description="Total units inspected in window (units).")
    rejected_units: int = Field(..., ge=0, description="Units failing quality inspection (units).")
    defect_rate: float = Field(..., ge=0.0, le=1.0, description="Defect ratio between 0.0 and 1.0.")


class ProductionLine(BaseModel):
    """Production line throughput and downtime cost profile."""

    production_line_id: str = Field(..., description="Unique production line identifier.")
    name: str = Field(..., description="Human-readable production line name.")
    target_units_per_hour: float = Field(..., ge=0.0, description="Nominal target throughput (units/hour).")
    actual_units_per_hour: float = Field(..., ge=0.0, description="Observed actual throughput (units/hour).")
    cost_per_downtime_hour: float = Field(..., ge=0.0, description="Direct downtime cost in INR per hour (INR/h).")


class CustomerOrder(BaseModel):
    """Customer order fulfillment obligation linked to a production line."""

    order_id: str = Field(..., description="Unique customer order identifier.")
    production_line_id: str = Field(..., description="Assigned production line ID.")
    quantity: int = Field(..., gt=0, description="Total ordered quantity (units).")
    remaining_quantity: int = Field(..., ge=0, description="Units yet to be produced (units).")
    delivery_deadline: datetime = Field(..., description="ISO 8601 contractual delivery deadline.")
    priority: OrderPriority = Field(..., description="Commercial priority tier.")
    delay_penalty: float = Field(..., ge=0.0, description="Late delivery penalty in INR.")


class PlantSnapshot(BaseModel):
    """Complete operational snapshot of the manufacturing plant."""

    timestamp: datetime = Field(..., description="ISO 8601 timestamp of the snapshot.")
    machine_readings: list[MachineReading]
    inventory: list[InventoryStatus]
    workforce: list[WorkforceStatus]
    quality: list[QualityReading]
    production_lines: list[ProductionLine]
    customer_orders: list[CustomerOrder]


class PredictionResult(BaseModel):
    """ML prediction and anomaly detection output for a plant entity."""

    entity_id: str = Field(..., description="Target entity ID (machine, material, shift, or line).")
    disruption_type: DisruptionType = Field(..., description="Predicted disruption category.")
    probability: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Predicted disruption probability in [0.0, 1.0], or null when unavailable.",
    )
    anomaly_score: float | None = Field(
        default=None,
        description="Isolation Forest anomaly score (higher/normalized per model contract), or null when unavailable.",
    )
    prediction_window_minutes: int = Field(
        default=DEFAULT_PREDICTION_WINDOW_MINUTES,
        gt=0,
        description="Lookahead horizon in minutes (min).",
    )
    risk_level: RiskLevel = Field(..., description="Assessed operational risk tier.")
    contributing_factors: list[str] = Field(
        default_factory=list, description="Key telemetry/operational drivers behind the prediction."
    )
    timestamp: datetime = Field(..., description="ISO 8601 timestamp when prediction was generated.")


class BusinessImpact(BaseModel):
    """Quantified operational and financial impact in INR."""

    affected_production_lines: list[str] = Field(default_factory=list)
    affected_customer_orders: list[str] = Field(default_factory=list)
    estimated_downtime_hours: float = Field(..., ge=0.0, description="Estimated production stoppage duration (hours).")
    estimated_units_lost: float = Field(..., ge=0.0, description="Estimated unproduced output (units).")
    estimated_financial_loss: float = Field(
        ..., ge=0.0, description="Worst-case unmitigated financial loss in INR."
    )
    expected_financial_loss: float | None = Field(
        default=None,
        ge=0.0,
        description="Probability-weighted expected loss in INR (null if probability is unavailable).",
    )


class Intervention(BaseModel):
    """Simulated mitigation action with cost-benefit trade-off in INR."""

    intervention_id: str = Field(..., description="Unique intervention identifier.")
    title: str = Field(..., description="Short action title.")
    description: str = Field(..., description="Operational steps required for this intervention.")
    intervention_cost: float = Field(..., ge=0.0, description="Direct execution cost in INR.")
    estimated_residual_loss: float = Field(
        ..., ge=0.0, description="Remaining disruption loss after intervention in INR."
    )
    estimated_total_cost: float = Field(
        ..., ge=0.0, description="Total cost = intervention_cost + estimated_residual_loss (INR)."
    )
    estimated_savings: float = Field(
        ..., description="Net financial savings compared to inaction in INR."
    )
    estimated_delay_minutes: int = Field(
        ..., ge=0, description="Residual schedule delay in minutes (min)."
    )
    feasible: bool = Field(..., description="Whether constraints allow executing this intervention.")
    feasibility_reason: str = Field(..., description="Explanation of feasibility or constraint blockers.")


class AIRecommendation(BaseModel):
    """Structured generative AI operational explanation and action recommendation."""

    summary: str = Field(..., description="Concise executive summary of the disruption.")
    likely_root_causes: list[str] = Field(default_factory=list, description="Probable technical/operational causes.")
    recommended_intervention_id: str = Field(..., description="ID of the recommended intervention.")
    reasoning: str = Field(..., description="Cost-benefit and operational rationale.")
    urgency: RiskLevel = Field(..., description="Recommended response urgency.")
    suggested_department: str = Field(..., description="Responsible plant team/department.")


class DisruptionAlert(BaseModel):
    """End-to-end prioritized alert combining prediction, impact, options, and AI guidance."""

    alert_id: str = Field(..., description="Unique alert identifier.")
    prediction: PredictionResult
    business_impact: BusinessImpact
    interventions: list[Intervention] = Field(default_factory=list)
    recommendation: AIRecommendation | None = Field(
        default=None, description="Optional AI recommendation (null until generated)."
    )
    status: AlertStatus = Field(default=AlertStatus.OPEN, description="Current alert workflow status.")
    created_at: datetime = Field(..., description="ISO 8601 timestamp when alert was created.")


# ---------------------------------------------------------------------------
# API Request & Response Schemas
# ---------------------------------------------------------------------------


class ErrorResponse(BaseModel):
    """Standardized API error payload."""

    error: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Human-readable error description.")
    details: dict[str, Any] | None = Field(default=None, description="Optional structured error context.")
    timestamp: datetime = Field(..., description="ISO 8601 UTC timestamp.")
    path: str = Field(..., description="Request path where the error occurred.")


class HealthResponse(BaseModel):
    """Response for GET /api/health."""

    status: str = Field(..., description="Service health state ('ok').")
    service: str = Field(..., description="Application name.")
    version: str = Field(..., description="Application version.")
    environment: str = Field(..., description="Runtime environment.")
    use_mock_data: bool = Field(..., description="Whether backend serves scaffold mock responses.")
    nvidia_configured: bool = Field(..., description="Whether NVIDIA_API_KEY is configured.")
    database_ready: bool = Field(..., description="Whether SQLite database initialized cleanly.")
    timestamp: datetime = Field(..., description="ISO 8601 UTC timestamp.")


class DashboardKPIs(BaseModel):
    """High-level plant KPI metrics for dashboard header cards."""

    overall_oee_percent: float = Field(..., ge=0.0, le=100.0, description="Plant OEE percentage (%).")
    active_alerts_count: int = Field(..., ge=0)
    critical_machines_count: int = Field(..., ge=0)
    total_expected_loss_inr: float = Field(..., ge=0.0, description="Total expected loss across open alerts (INR).")
    currency: str = Field(default=CURRENCY_CODE)


class DashboardResponse(BaseModel):
    """Response for GET /api/dashboard."""

    is_mock: bool = Field(..., description="True when returning scaffold mock data instead of live pipeline.")
    data_source: str = Field(..., description="Explicit provenance label (e.g., 'mock_scaffold_data').")
    kpis: DashboardKPIs
    snapshot: PlantSnapshot
    top_alerts: list[DisruptionAlert]


class MachinesResponse(BaseModel):
    """Response for GET /api/machines."""

    is_mock: bool
    data_source: str
    machines: list[MachineReading]
    total_count: int


class AlertsResponse(BaseModel):
    """Response for GET /api/alerts."""

    is_mock: bool
    data_source: str
    alerts: list[DisruptionAlert]
    total_count: int


class AlertImpactResponse(BaseModel):
    """Response for GET /api/alerts/{alert_id}/impact."""

    is_mock: bool
    data_source: str
    alert_id: str
    business_impact: BusinessImpact
    dependency_path: list[str] = Field(
        default_factory=list, description="Ordered dependency propagation chain from root entity to orders."
    )


class ScenarioRequest(BaseModel):
    """Request for POST /api/scenario."""

    scenario_type: ScenarioType
    entity_id: str = Field(..., description="Target machine, material, shift, or production line ID.")
    severity: float = Field(default=0.8, ge=0.1, le=1.0, description="Optional scenario severity factor (0.1-1.0).")
    request_id: str | None = Field(
        default=None,
        description="Optional client idempotency key to prevent duplicate injection on timeout/retry.",
    )


class ScenarioResponse(BaseModel):
    """Response for POST /api/scenario."""

    is_mock: bool
    data_source: str
    scenario_type: ScenarioType
    entity_id: str
    message: str
    snapshot: PlantSnapshot
    generated_alerts: list[DisruptionAlert]


class SimulateRequest(BaseModel):
    """Request for POST /api/simulate."""

    alert_id: str = Field(..., description="Alert ID to simulate interventions against.")
    intervention_ids: list[str] | None = Field(
        default=None, description="Optional subset of intervention IDs to compare."
    )


class SimulateResponse(BaseModel):
    """Response for POST /api/simulate."""

    is_mock: bool
    data_source: str
    alert_id: str
    baseline_expected_loss_inr: float = Field(..., ge=0.0)
    interventions: list[Intervention]
    best_intervention_id: str | None = None


class RecommendRequest(BaseModel):
    """Request for POST /api/recommend."""

    alert_id: str = Field(..., description="Alert ID requiring AI explanation and recommendation.")


class RecommendResponse(BaseModel):
    """Response for POST /api/recommend."""

    is_mock: bool
    data_source: str
    alert_id: str
    recommendation: AIRecommendation


class ApproveInterventionRequest(BaseModel):
    """Request for POST /api/alerts/{alert_id}/approve."""

    intervention_id: str = Field(..., description="Selected intervention ID to approve in simulated state.")
    approved_by: str = Field(default="Plant Supervisor", description="Approver name or role.")
    notes: str | None = Field(default=None, description="Optional operator approval note.")


class ApproveInterventionResponse(BaseModel):
    """Response for POST /api/alerts/{alert_id}/approve."""

    model_config = ConfigDict(extra="forbid")

    is_mock: bool
    data_source: str
    alert_id: str
    intervention_id: str
    new_status: AlertStatus
    simulated_only: bool = Field(
        default=True,
        description="Always True: confirms approval updates simulated application state only.",
    )
    message: str
    approved_at: datetime
