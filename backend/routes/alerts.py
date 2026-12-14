"""Disruption alert management API routes.

Endpoints:
- GET /api/alerts
- GET /api/alerts/{alert_id}/impact
- POST /api/alerts/{alert_id}/approve

Owned by: Member 4 — Backend.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from backend.config import get_settings
from backend.database import get_connection
from backend.services.orchestrator import (
    MOCK_DATA_SOURCE_LABEL,
    analyze_plant,
    approve_mock_intervention,
    build_mock_alerts,
)
from data_engine.simulator import get_plant_snapshot
from shared.schemas import (
    AlertImpactResponse,
    AlertsResponse,
    ApproveInterventionRequest,
    ApproveInterventionResponse,
)

router = APIRouter(tags=["Alerts"])


@router.get("/alerts", response_model=AlertsResponse)
def get_alerts() -> AlertsResponse:
    """Return prioritized manufacturing disruption alerts."""
    settings = get_settings()
    if settings.use_mock_data:
        alerts = build_mock_alerts()
        return AlertsResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            alerts=alerts,
            total_count=len(alerts),
        )

    snapshot = get_plant_snapshot()
    alerts = analyze_plant(snapshot)
    return AlertsResponse(
        is_mock=False,
        data_source="live_pipeline",
        alerts=alerts,
        total_count=len(alerts),
    )


@router.get("/alerts/{alert_id}/impact", response_model=AlertImpactResponse)
def get_alert_impact(alert_id: str) -> AlertImpactResponse:
    """Return cascading business impact and dependency chain for an alert."""
    settings = get_settings()
    if settings.use_mock_data:
        alerts = build_mock_alerts()
        matched = next((a for a in alerts if a.alert_id == alert_id), None)
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mock alert '{alert_id}' not found.",
            )
        path = [
            matched.prediction.entity_id,
            *matched.business_impact.affected_production_lines,
            *matched.business_impact.affected_customer_orders,
        ]
        return AlertImpactResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            alert_id=alert_id,
            business_impact=matched.business_impact,
            dependency_path=path,
        )

    # TODO (Member 4): Query persisted alert or compute impact via decision_engine.
    raise NotImplementedError(
        "TODO (Member 4): Implement live alert impact lookup in backend/routes/alerts.py."
    )


@router.post("/alerts/{alert_id}/approve", response_model=ApproveInterventionResponse)
def approve_alert_intervention(
    alert_id: str,
    payload: ApproveInterventionRequest,
) -> ApproveInterventionResponse:
    """Approve a simulated intervention for an alert (updates simulated state only)."""
    settings = get_settings()
    approved_at = datetime.now(timezone.utc)

    # Record simulated approval audit log in SQLite without executing any real machine control.
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO intervention_approvals (
                alert_id, intervention_id, approved_by, notes, simulated_only, approved_at
            ) VALUES (?, ?, ?, ?, 1, ?)
            """,
            (
                alert_id,
                payload.intervention_id,
                payload.approved_by,
                payload.notes,
                approved_at.isoformat(),
            ),
        )
        conn.commit()

    if settings.use_mock_data:
        alerts = build_mock_alerts()
        matched = next((a for a in alerts if a.alert_id == alert_id), None)
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mock alert '{alert_id}' not found.",
            )
        new_status = approve_mock_intervention(alert_id)
        return ApproveInterventionResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            alert_id=alert_id,
            intervention_id=payload.intervention_id,
            new_status=new_status,
            simulated_only=True,
            message=(
                f"Simulated intervention '{payload.intervention_id}' approved for alert '{alert_id}'. "
                "No real industrial equipment was modified."
            ),
            approved_at=approved_at,
        )

    # TODO (Member 4): Update persisted alert status in SQLite when live mode is implemented.
    raise NotImplementedError(
        "TODO (Member 4): Implement live intervention approval persistence in backend/routes/alerts.py."
    )
