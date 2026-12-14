"""Dashboard API route (GET /api/dashboard).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter

from backend.config import get_settings
from backend.services.orchestrator import (
    MOCK_DATA_SOURCE_LABEL,
    analyze_plant,
    build_mock_alerts,
    build_mock_kpis,
    build_mock_snapshot,
)
from data_engine.simulator import get_plant_snapshot
from shared.schemas import DashboardResponse

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard() -> DashboardResponse:
    """Return high-level plant KPIs, snapshot summary, and top disruption alerts."""
    settings = get_settings()
    if settings.use_mock_data:
        snapshot = build_mock_snapshot()
        alerts = build_mock_alerts()
        kpis = build_mock_kpis(snapshot, alerts)
        return DashboardResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            kpis=kpis,
            snapshot=snapshot,
            top_alerts=alerts,
        )

    # TODO (Member 4): Compute real DashboardKPIs from live snapshot and alerts.
    snapshot = get_plant_snapshot()
    alerts = analyze_plant(snapshot)
    kpis = build_mock_kpis(snapshot, alerts)
    return DashboardResponse(
        is_mock=False,
        data_source="live_pipeline",
        kpis=kpis,
        snapshot=snapshot,
        top_alerts=alerts,
    )
