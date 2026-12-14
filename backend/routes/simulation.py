"""Scenario injection and what-if simulation API routes.

Endpoints:
- POST /api/scenario
- POST /api/simulate

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter, HTTPException, status

from backend.config import get_settings
from backend.services.orchestrator import (
    MOCK_DATA_SOURCE_LABEL,
    analyze_plant,
    build_mock_alerts,
    build_mock_scenario_response,
)
from data_engine.simulator import inject_scenario
from shared.schemas import (
    ScenarioRequest,
    ScenarioResponse,
    SimulateRequest,
    SimulateResponse,
)

router = APIRouter(tags=["Simulation"])


@router.post("/scenario", response_model=ScenarioResponse)
def trigger_scenario(payload: ScenarioRequest) -> ScenarioResponse:
    """Inject a simulated disruption scenario into the plant state."""
    settings = get_settings()
    if settings.use_mock_data:
        snapshot, alerts = build_mock_scenario_response(
            scenario_type=payload.scenario_type,
            entity_id=payload.entity_id,
            severity=payload.severity,
        )
        return ScenarioResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            scenario_type=payload.scenario_type,
            entity_id=payload.entity_id,
            message=f"Mock scenario '{payload.scenario_type.value}' injected for '{payload.entity_id}'.",
            snapshot=snapshot,
            generated_alerts=alerts,
        )

    snapshot = inject_scenario(payload.scenario_type, payload.entity_id)
    alerts = analyze_plant(snapshot)
    return ScenarioResponse(
        is_mock=False,
        data_source="live_pipeline",
        scenario_type=payload.scenario_type,
        entity_id=payload.entity_id,
        message=f"Scenario '{payload.scenario_type.value}' injected for '{payload.entity_id}'.",
        snapshot=snapshot,
        generated_alerts=alerts,
    )


@router.post("/simulate", response_model=SimulateResponse)
def simulate_what_if(payload: SimulateRequest) -> SimulateResponse:
    """Compare feasible what-if interventions for a specific disruption alert."""
    settings = get_settings()
    if settings.use_mock_data:
        alerts = build_mock_alerts()
        matched = next((a for a in alerts if a.alert_id == payload.alert_id), None)
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mock alert '{payload.alert_id}' not found.",
            )
        interventions = matched.interventions
        if payload.intervention_ids:
            allowed = set(payload.intervention_ids)
            interventions = [i for i in interventions if i.intervention_id in allowed]
        best = max(
            (i for i in interventions if i.feasible),
            key=lambda item: item.estimated_savings,
            default=None,
        )
        baseline = (
            matched.business_impact.expected_financial_loss
            or matched.business_impact.estimated_financial_loss
        )
        return SimulateResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            alert_id=payload.alert_id,
            baseline_expected_loss_inr=baseline,
            interventions=interventions,
            best_intervention_id=best.intervention_id if best else None,
        )

    # TODO (Member 4): Resolve alert, snapshot, and call decision_engine.simulate_interventions.
    raise NotImplementedError(
        "TODO (Member 4): Implement live what-if simulation endpoint in backend/routes/simulation.py."
    )
