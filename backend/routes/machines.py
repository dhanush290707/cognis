"""Machine telemetry API route (GET /api/machines).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter

from backend.schemas import MachinesResponse
from backend.services.integration_service import integration_service

router = APIRouter(tags=["Machines"])


@router.get("/machines", response_model=MachinesResponse)
def get_machines() -> MachinesResponse:
    """Return latest machine telemetry readings across all production lines."""
    machines, is_mock, data_source = integration_service.get_machines()
    return MachinesResponse(
        is_mock=is_mock,
        data_source=data_source,
        machines=machines,
        total_count=len(machines),
    )
