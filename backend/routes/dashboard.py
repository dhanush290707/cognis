"""Dashboard API route (GET /api/dashboard).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter

from backend.schemas import DashboardResponse, WorkflowResponse
from backend.services.integration_service import integration_service

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard() -> DashboardResponse:
    """Return high-level plant KPIs, snapshot summary, and top disruption alerts."""
    return integration_service.get_dashboard()


@router.post("/workflow/run", response_model=WorkflowResponse)
def run_workflow() -> WorkflowResponse:
    """Execute the full 10-step PlantPulse AI end-to-end orchestration workflow."""
    return integration_service.run_end_to_end_workflow()
