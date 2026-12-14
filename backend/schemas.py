"""Backend schema re-exports and workflow DTOs for PlantPulse AI / Cognis.

Re-exports the canonical contracts from ``shared.schemas`` and ``shared.enums``
so backend routes, services, and tests have a single clean import surface, plus
backend-specific workflow/adapter DTOs.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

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
    AlertImpactResponse,
    AlertsResponse,
    ApproveInterventionRequest,
    ApproveInterventionResponse,
    BusinessImpact,
    CustomerOrder,
    DashboardKPIs,
    DashboardResponse,
    DisruptionAlert,
    ErrorResponse,
    HealthResponse,
    Intervention,
    InventoryStatus,
    MachineReading,
    MachinesResponse,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
    QualityReading,
    RecommendRequest,
    RecommendResponse,
    ScenarioRequest,
    ScenarioResponse,
    SimulateRequest,
    SimulateResponse,
    WorkforceStatus,
)


class MachinePredictionSummary(BaseModel):
    """Normalized AI prediction summary aligned with the PlantPulse AI adapter spec."""

    machine_id: str
    failure_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    risk_level: str
    prediction_window_minutes: int = 60
    anomaly_detected: bool = False
    anomaly_score: float | None = None
    contributing_factors: list[str] = Field(default_factory=list)


class WorkflowResponse(BaseModel):
    """Complete end-to-end orchestration result returned by integration_service."""

    is_mock: bool
    data_source: str
    snapshot: PlantSnapshot
    kpis: DashboardKPIs
    alerts: list[DisruptionAlert]
    executed_at: datetime
    steps_completed: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


__all__ = [
    "AIRecommendation",
    "AlertImpactResponse",
    "AlertStatus",
    "AlertsResponse",
    "ApproveInterventionRequest",
    "ApproveInterventionResponse",
    "BusinessImpact",
    "CustomerOrder",
    "DashboardKPIs",
    "DashboardResponse",
    "DisruptionAlert",
    "DisruptionType",
    "ErrorResponse",
    "HealthResponse",
    "Intervention",
    "InventoryStatus",
    "MachinePredictionSummary",
    "MachineReading",
    "MachineStatus",
    "MachinesResponse",
    "OrderPriority",
    "PlantSnapshot",
    "PredictionResult",
    "ProductionLine",
    "QualityReading",
    "RecommendRequest",
    "RecommendResponse",
    "RiskLevel",
    "ScenarioRequest",
    "ScenarioResponse",
    "ScenarioType",
    "SimulateRequest",
    "SimulateResponse",
    "WorkflowResponse",
    "WorkforceStatus",
]
