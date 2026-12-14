"""Disruption alert management API routes.

Endpoints:
- GET /api/alerts
- GET /api/alerts/{alert_id}/impact
- POST /api/alerts/{alert_id}/approve
- GET /api/alerts/approvals

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter, HTTPException, status

from backend.schemas import (
    AlertImpactResponse,
    AlertsResponse,
    ApproveInterventionRequest,
    ApproveInterventionResponse,
)
from backend.services.integration_service import integration_service

router = APIRouter(tags=["Alerts"])


@router.get("/alerts", response_model=AlertsResponse)
def get_alerts() -> AlertsResponse:
    """Return prioritized manufacturing disruption alerts."""
    alerts, is_mock, data_source = integration_service.get_alerts()
    return AlertsResponse(
        is_mock=is_mock,
        data_source=data_source,
        alerts=alerts,
        total_count=len(alerts),
    )


@router.get("/alerts/approvals")
def list_intervention_approvals(alert_id: str | None = None) -> dict:
    """Return persisted simulated intervention approval audit history from SQLite."""
    history = integration_service.get_approval_history(alert_id=alert_id)
    return {"approvals": history, "total_count": len(history)}


@router.get("/alerts/{alert_id}/impact", response_model=AlertImpactResponse)
def get_alert_impact(alert_id: str) -> AlertImpactResponse:
    """Return cascading business impact and dependency chain for an alert."""
    impact = integration_service.get_alert_impact(alert_id)
    if impact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )
    return impact


@router.post("/alerts/{alert_id}/approve", response_model=ApproveInterventionResponse)
def approve_alert_intervention(
    alert_id: str,
    payload: ApproveInterventionRequest,
) -> ApproveInterventionResponse:
    """Approve a simulated intervention for an alert (updates simulated state & SQLite)."""
    result = integration_service.approve_intervention(
        alert_id=alert_id,
        intervention_id=payload.intervention_id,
        approved_by=payload.approved_by,
        notes=payload.notes,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )
    return result
