"""Operational data repository interface for snapshots and telemetry history.

Provides process-level snapshot persistence alongside accessors for trailing
machine telemetry and quality readings produced by ``data_engine.simulator``
and ``data_engine.data_loader``.

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

import pandas as pd

from data_engine.simulator import (
    get_simulated_machine_history,
    get_simulated_quality_history,
)
from shared.schemas import PlantSnapshot, QualityReading

_LATEST_SNAPSHOT: PlantSnapshot | None = None
_SNAPSHOT_HISTORY: list[PlantSnapshot] = []


class OperationalRepository:
    """Persistence and retrieval repository for simulated plant state and telemetry history."""

    def save_snapshot(self, snapshot: PlantSnapshot) -> None:
        """Persist a PlantSnapshot in memory for historical tracking."""
        global _LATEST_SNAPSHOT
        _LATEST_SNAPSHOT = snapshot
        _SNAPSHOT_HISTORY.append(snapshot)
        if len(_SNAPSHOT_HISTORY) > 64:
            del _SNAPSHOT_HISTORY[:-64]

    def get_latest_snapshot(self) -> PlantSnapshot | None:
        """Fetch the most recent stored PlantSnapshot, if any."""
        return _LATEST_SNAPSHOT

    def get_machine_history(self, limit: int = 270) -> pd.DataFrame:
        """Return contiguous 5-minute historical machine telemetry for trailing windows."""
        return get_simulated_machine_history(limit=limit)

    def get_quality_history(self, limit: int = 90) -> list[QualityReading]:
        """Return recent quality inspection history aligned with simulator steps."""
        return get_simulated_quality_history(limit=limit)
