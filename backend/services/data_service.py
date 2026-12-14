"""Data Engine adapter service (Member 2 integration boundary).

Connects cleanly to ``data_engine.simulator`` and ``data_engine.repository`` when
implemented. When ``USE_MOCK_DATA=true`` and the Data Engine is still stubbed or
unavailable, provides a stateful, clearly labelled mock plant state that supports
realistic scenario injection without duplicating Member 2's training logic.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from backend.config import get_settings
from backend.services.orchestrator import build_mock_snapshot
from shared.enums import MachineStatus, ScenarioType
from shared.schemas import (
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    WorkforceStatus,
)

MOCK_ADAPTER_SOURCE = "mock_adapter"

try:
    from data_engine.simulator import (
        get_plant_snapshot as _real_get_plant_snapshot,
        inject_scenario as _real_inject_scenario,
    )

    _DATA_ENGINE_IMPORTED = True
except ImportError:
    _real_get_plant_snapshot = None
    _real_inject_scenario = None
    _DATA_ENGINE_IMPORTED = False


class DataService:
    """Adapter around Member 2's Data Engine with explicit mock-mode fallback."""

    def __init__(self) -> None:
        self._mock_snapshot: PlantSnapshot | None = None

    def reset_mock_state(self) -> None:
        """Reset stateful mock plant snapshot back to baseline."""
        self._mock_snapshot = None

    def _ensure_mock_snapshot(self) -> PlantSnapshot:
        if self._mock_snapshot is None:
            self._mock_snapshot = build_mock_snapshot()
        return self._mock_snapshot

    def get_snapshot(self, allow_mock: bool | None = None) -> tuple[PlantSnapshot, bool, str]:
        """Fetch current PlantSnapshot from Data Engine or labelled mock adapter.

        Returns:
            Tuple of ``(snapshot, is_mock, data_source)``.
        """
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock

        if _DATA_ENGINE_IMPORTED and _real_get_plant_snapshot is not None:
            try:
                snapshot = _real_get_plant_snapshot()
                return snapshot, False, "data_engine"
            except NotImplementedError:
                if not use_mock:
                    raise
            except Exception:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Data Engine (data_engine.simulator.get_plant_snapshot) is not yet implemented."
            )

        return self._ensure_mock_snapshot(), True, MOCK_ADAPTER_SOURCE

    def get_machines(self, allow_mock: bool | None = None) -> tuple[list[MachineReading], bool, str]:
        """Return latest machine sensor readings."""
        snapshot, is_mock, source = self.get_snapshot(allow_mock=allow_mock)
        return snapshot.machine_readings, is_mock, source

    def get_inventory(self, allow_mock: bool | None = None) -> tuple[list[InventoryStatus], bool, str]:
        """Return current raw material inventory status."""
        snapshot, is_mock, source = self.get_snapshot(allow_mock=allow_mock)
        return snapshot.inventory, is_mock, source

    def get_workforce(self, allow_mock: bool | None = None) -> tuple[list[WorkforceStatus], bool, str]:
        """Return shift workforce availability."""
        snapshot, is_mock, source = self.get_snapshot(allow_mock=allow_mock)
        return snapshot.workforce, is_mock, source

    def inject_scenario(
        self,
        scenario_type: ScenarioType,
        entity_id: str,
        severity: float = 0.85,
        allow_mock: bool | None = None,
    ) -> tuple[PlantSnapshot, bool, str]:
        """Inject a disruption scenario into the Data Engine or stateful mock snapshot."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock

        if _DATA_ENGINE_IMPORTED and _real_inject_scenario is not None:
            try:
                snapshot = _real_inject_scenario(scenario_type, entity_id)
                return snapshot, False, "data_engine"
            except NotImplementedError:
                if not use_mock:
                    raise
            except Exception:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Data Engine (data_engine.simulator.inject_scenario) is not yet implemented."
            )

        snapshot = self._apply_mock_scenario(
            self._ensure_mock_snapshot(),
            scenario_type=scenario_type,
            entity_id=entity_id,
            severity=severity,
        )
        self._mock_snapshot = snapshot
        return snapshot, True, MOCK_ADAPTER_SOURCE

    def update_mock_after_approval(self, entity_id: str) -> None:
        """Reflect an approved preventive maintenance action in mock state if present."""
        if self._mock_snapshot is None:
            return
        now = datetime.now(timezone.utc)
        updated_machines: list[MachineReading] = []
        for machine in self._mock_snapshot.machine_readings:
            if machine.machine_id == entity_id:
                updated_machines.append(
                    machine.model_copy(
                        update={
                            "machine_status": MachineStatus.MAINTENANCE,
                            "timestamp": now,
                        }
                    )
                )
            else:
                updated_machines.append(machine)
        self._mock_snapshot = self._mock_snapshot.model_copy(
            update={"machine_readings": updated_machines, "timestamp": now}
        )

    @staticmethod
    def _apply_mock_scenario(
        snapshot: PlantSnapshot,
        scenario_type: ScenarioType,
        entity_id: str,
        severity: float,
    ) -> PlantSnapshot:
        """Apply a deterministic simulated disruption to a copy of the PlantSnapshot."""
        now = datetime.now(timezone.utc)
        clamped_sev = max(0.1, min(1.0, severity))
        affected_line_id: str | None = None

        machines = []
        for m in snapshot.machine_readings:
            if scenario_type == ScenarioType.MACHINE_DEGRADATION and m.machine_id == entity_id:
                affected_line_id = m.production_line_id
                new_temp = round(72.0 + 25.0 * clamped_sev, 1)
                new_vib = round(2.1 + 5.7 * clamped_sev, 1)
                new_hours_maint = max(m.hours_since_maintenance, round(320.0 + 180.0 * clamped_sev, 1))
                new_cycle = round(m.cycle_time_seconds * (1.0 + 0.35 * clamped_sev), 1)
                new_status = (
                    MachineStatus.CRITICAL if clamped_sev >= 0.75 else MachineStatus.DEGRADED
                )
                machines.append(
                    m.model_copy(
                        update={
                            "timestamp": now,
                            "temperature_c": new_temp,
                            "vibration_mm_s": new_vib,
                            "hours_since_maintenance": new_hours_maint,
                            "cycle_time_seconds": new_cycle,
                            "machine_status": new_status,
                        }
                    )
                )
            else:
                machines.append(m)

        inventory = []
        for inv in snapshot.inventory:
            if scenario_type == ScenarioType.MATERIAL_SHORTAGE and (
                inv.material_id == entity_id or inv.production_line_id == entity_id
            ):
                affected_line_id = inv.production_line_id
                depleted_qty = round(max(25.0, inv.minimum_stock_level * (1.0 - 0.75 * clamped_sev)), 1)
                inventory.append(
                    inv.model_copy(
                        update={
                            "available_quantity": depleted_qty,
                            "replenishment_eta_hours": round(inv.replenishment_eta_hours + 2.5 * clamped_sev, 1),
                        }
                    )
                )
            else:
                inventory.append(inv)

        workforce = []
        for wf in snapshot.workforce:
            if scenario_type == ScenarioType.WORKFORCE_SHORTAGE and (
                wf.shift_id == entity_id or wf.production_line_id == entity_id
            ):
                affected_line_id = wf.production_line_id
                reduced_workers = max(2, int(round(wf.required_workers * (1.0 - 0.5 * clamped_sev))))
                workforce.append(wf.model_copy(update={"available_workers": reduced_workers}))
            else:
                workforce.append(wf)

        quality = []
        for q in snapshot.quality:
            if scenario_type == ScenarioType.QUALITY_DEVIATION and q.production_line_id == entity_id:
                affected_line_id = q.production_line_id
                new_rate = round(min(0.35, 0.04 + 0.16 * clamped_sev), 4)
                new_rejected = int(round(q.inspected_units * new_rate))
                quality.append(
                    q.model_copy(
                        update={
                            "timestamp": now,
                            "defect_rate": new_rate,
                            "rejected_units": new_rejected,
                        }
                    )
                )
            else:
                quality.append(q)

        lines = []
        for line in snapshot.production_lines:
            if affected_line_id and line.production_line_id == affected_line_id:
                reduced_actual = round(line.target_units_per_hour * max(0.35, 1.0 - 0.4 * clamped_sev), 1)
                lines.append(line.model_copy(update={"actual_units_per_hour": reduced_actual}))
            else:
                lines.append(line)

        return snapshot.model_copy(
            update={
                "timestamp": now,
                "machine_readings": machines,
                "inventory": inventory,
                "workforce": workforce,
                "quality": quality,
                "production_lines": lines,
            }
        )

    def get_module_status(self) -> dict[str, Any]:
        """Report whether the real Data Engine module is importable."""
        return {
            "imported": _DATA_ENGINE_IMPORTED,
            "module": "data_engine.simulator",
        }


data_service = DataService()
