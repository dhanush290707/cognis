"""Machine telemetry API route (GET /api/machines).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter

from backend.config import get_settings
from backend.services.orchestrator import MOCK_DATA_SOURCE_LABEL, build_mock_snapshot
from data_engine.simulator import get_plant_snapshot
from shared.schemas import MachinesResponse

router = APIRouter(tags=["Machines"])


@router.get("/machines", response_model=MachinesResponse)
def get_machines() -> MachinesResponse:
    """Return latest machine telemetry readings across all production lines."""
    settings = get_settings()
    if settings.use_mock_data:
        snapshot = build_mock_snapshot()
        return MachinesResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            machines=snapshot.machine_readings,
            total_count=len(snapshot.machine_readings),
        )

    snapshot = get_plant_snapshot()
    return MachinesResponse(
        is_mock=False,
        data_source="live_simulator",
        machines=snapshot.machine_readings,
        total_count=len(snapshot.machine_readings),
    )
