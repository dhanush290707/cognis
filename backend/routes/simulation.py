"""Scenario injection and what-if simulation API routes.

Endpoints:
- POST /api/scenario
- POST /api/simulate

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter, HTTPException, status

from backend.schemas import (
    ScenarioRequest,
    ScenarioResponse,
    SimulateRequest,
    SimulateResponse,
)
from backend.services.integration_service import integration_service

router = APIRouter(tags=["Simulation"])


@router.post("/scenario", response_model=ScenarioResponse)
def trigger_scenario(payload: ScenarioRequest) -> ScenarioResponse:
    """Inject a simulated disruption scenario into the plant state."""
    return integration_service.inject_scenario(
        scenario_type=payload.scenario_type,
        entity_id=payload.entity_id,
        severity=payload.severity,
        request_id=payload.request_id,
    )


@router.post("/simulate", response_model=SimulateResponse)
def simulate_what_if(payload: SimulateRequest) -> SimulateResponse:
    """Compare feasible what-if interventions for a specific disruption alert."""
    result = integration_service.simulate_what_if(
        alert_id=payload.alert_id,
        intervention_ids=payload.intervention_ids,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{payload.alert_id}' not found.",
        )
    return result
