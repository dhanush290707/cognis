"""Data Engine module for synthetic manufacturing telemetry and scenario simulation.

Owned by: Member 2 — Data Engine.
"""

from data_engine.generate_data import generate_training_data
from data_engine.simulator import get_plant_snapshot, inject_scenario

__all__ = [
    "generate_training_data",
    "get_plant_snapshot",
    "inject_scenario",
]
