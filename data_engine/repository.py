"""Operational data repository interface for snapshots and scenario state.

Owned by: Member 2 — Data Engine.
"""

from shared.schemas import PlantSnapshot


class OperationalRepository:
    """Persistence and retrieval interface for simulated plant state.

    TODO (Member 2): Implement SQLite or in-memory state persistence for
    snapshots, baseline metrics, and injected scenarios.
    """

    def save_snapshot(self, snapshot: PlantSnapshot) -> None:
        """Persist a PlantSnapshot for historical tracking."""
        # TODO (Member 2): Store snapshot telemetry in SQLite or local cache.
        raise NotImplementedError(
            "TODO (Member 2): Implement OperationalRepository.save_snapshot()."
        )

    def get_latest_snapshot(self) -> PlantSnapshot | None:
        """Fetch the most recent stored PlantSnapshot, if any."""
        # TODO (Member 2): Query latest snapshot from storage.
        raise NotImplementedError(
            "TODO (Member 2): Implement OperationalRepository.get_latest_snapshot()."
        )
