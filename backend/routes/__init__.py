"""API route modules for PlantPulse AI."""

from backend.routes.alerts import router as alerts_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.machines import router as machines_router
from backend.routes.recommendations import router as recommendations_router
from backend.routes.simulation import router as simulation_router

__all__ = [
    "alerts_router",
    "dashboard_router",
    "machines_router",
    "recommendations_router",
    "simulation_router",
]
