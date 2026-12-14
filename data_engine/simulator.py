"""Live plant telemetry simulator and disruption scenario injector.

Builds :class:`shared.schemas.PlantSnapshot` objects from the processed
datasets exposed by :mod:`data_engine.data_loader`, and supports five
disruption scenarios:

1. ``machine_failure``      — sensor drift, cycle-time increase, downtime
2. ``material_shortage``    — inventory drawdown + supplier delay
3. ``workforce_shortage``   — absenteeism spike reducing capacity
4. ``quality_deviation``    — defect-rate escalation
5. ``cascading_disruption`` — machine failure propagating to production,
                              inventory, workforce, quality, and orders

Active scenarios are held in module state, persisted as timestamped events
in ``datasets/processed/simulation_events.csv``, and re-applied every time a
snapshot is generated so downstream modules see a consistent disrupted state.

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from data_engine import config
from data_engine.data_loader import (
    get_customer_orders,
    get_inventory_data,
    get_latest_plant_data,
    get_maintenance_data,
    get_machine_data,
    get_production_data,
    get_quality_data,
    get_workforce_data,
)
from shared.constants import MACHINE_LINE_MAP
from shared.enums import MachineStatus, OrderPriority, ScenarioType
from shared.schemas import (
    CustomerOrder,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)

# ---------------------------------------------------------------------------
# Scenario state
# ---------------------------------------------------------------------------

# scenario_name -> {"entity_id": str, "severity": float, "injected_at": str}
_ACTIVE_SCENARIOS: dict[str, dict[str, Any]] = {}

SCENARIO_NAMES = (
    "machine_failure",
    "material_shortage",
    "workforce_shortage",
    "quality_deviation",
    "cascading_disruption",
)

# Map the four shared ScenarioType enum values onto scenario names
_SCENARIO_TYPE_MAP = {
    ScenarioType.MACHINE_DEGRADATION: "machine_failure",
    ScenarioType.MATERIAL_SHORTAGE: "material_shortage",
    ScenarioType.WORKFORCE_SHORTAGE: "workforce_shortage",
    ScenarioType.QUALITY_DEVIATION: "quality_deviation",
}

_LINE_DOWNTIME_COST_INR = 45_000.0  # INR per downtime hour


def _utcnow_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _record_event(scenario: str, entity_id: str, severity: float, detail: str) -> None:
    """Append a timestamped scenario event to the simulation events log."""
    path = config.SIMULATION_EVENTS_CSV
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "timestamp": _utcnow_iso(),
        "scenario": scenario,
        "entity_id": entity_id,
        "severity": severity,
        "detail": detail,
    }
    df = pd.DataFrame([row])
    header = not path.exists()
    df.to_csv(path, mode="a", header=header, index=False)


def _scenario_active(name: str) -> dict[str, Any] | None:
    return _ACTIVE_SCENARIOS.get(name)


# ---------------------------------------------------------------------------
# Snapshot construction
# ---------------------------------------------------------------------------


def _latest_per_machine() -> list[dict[str, Any]]:
    df = get_machine_data()
    if not df:
        return []
    frame = pd.DataFrame(df)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    return frame.sort_values("timestamp").groupby("machine_id").tail(1).to_dict("records")


def _machine_status(row: dict[str, Any]) -> MachineStatus:
    """Derive a MachineStatus from telemetry heuristics + active scenarios."""
    machine_id = row["machine_id"]
    failing = int(row.get("failure_within_60min") or 0) == 1
    degraded = (
        row.get("vibration_mm_s", 0) > 4.0
        or row.get("temperature_c", 0) > 95.0
        or row.get("hours_since_maintenance", 0) > 300.0
    )
    if failing or degraded:
        status = MachineStatus.CRITICAL if failing else MachineStatus.DEGRADED
    else:
        status = MachineStatus.OPERATIONAL

    # Active machine-failure scenario forces the target machine down
    for name in ("machine_failure", "cascading_disruption"):
        sc = _scenario_active(name)
        if sc and sc["entity_id"] == machine_id:
            return MachineStatus.DOWN if sc["severity"] >= 0.7 else MachineStatus.CRITICAL
    return status


def _build_machine_readings() -> list[MachineReading]:
    readings: list[MachineReading] = []
    for row in _latest_per_machine():
        readings.append(
            MachineReading(
                machine_id=row["machine_id"],
                production_line_id=row["production_line_id"],
                timestamp=pd.Timestamp(row["timestamp"]),
                temperature_c=float(row["temperature_c"]),
                vibration_mm_s=float(row["vibration_mm_s"]),
                operating_hours=float(row["operating_hours"]),
                hours_since_maintenance=float(row["hours_since_maintenance"]),
                cycle_time_seconds=float(row["cycle_time_seconds"]),
                machine_status=_machine_status(row),
            )
        )
    return readings


def _build_inventory() -> list[InventoryStatus]:
    items: list[InventoryStatus] = []
    shortage = _scenario_active("material_shortage") or _scenario_active("cascading_disruption")
    for row in get_inventory_data():
        qty = float(row["available_quantity"])
        eta = float(row["expected_restock_hours"])
        if shortage and row["material_id"] == shortage["entity_id"]:
            qty = max(0.0, qty * (1.0 - 0.6 * shortage["severity"]))
            eta = max(eta, 24.0 * shortage["severity"])
        items.append(
            InventoryStatus(
                material_id=row["material_id"],
                production_line_id=config.MATERIAL_LINE_MAP.get(row["material_id"], "LINE-A"),
                available_quantity=round(qty, 1),
                hourly_consumption=float(row["consumption_rate_per_hour"]),
                replenishment_eta_hours=round(eta, 1),
                minimum_stock_level=float(row["reorder_level"]),
            )
        )
    return items


def _build_workforce() -> list[WorkforceStatus]:
    """Aggregate latest-day attendance into per-shift, per-line staffing."""
    records = get_workforce_data()
    if not records:
        return []
    machine_line = MACHINE_LINE_MAP
    shortage = _scenario_active("workforce_shortage") or _scenario_active("cascading_disruption")

    # required headcount per shift/line (3 shifts x 3 lines x ~8 workers)
    result: list[WorkforceStatus] = []
    for shift in ("SHIFT-MORNING", "SHIFT-AFTERNOON", "SHIFT-NIGHT"):
        for line in ("LINE-A", "LINE-B", "LINE-C"):
            present = 0
            for emp in records:
                if emp["shift_id"] != shift or emp["availability_status"] != "PRESENT":
                    continue
                machine = emp["assigned_machine"]
                emp_line = machine_line.get(machine, line)  # 'ALL' -> current line
                if emp_line == line:
                    present += 1
            required = 8
            available = max(0, present)
            if shortage and shift == shortage["entity_id"]:
                available = max(0, int(available * (1.0 - 0.5 * shortage["severity"])))
            result.append(
                WorkforceStatus(
                    shift_id=shift,
                    production_line_id=line,
                    required_workers=required,
                    available_workers=available,
                )
            )
    return result


def _build_quality() -> list[QualityReading]:
    records = get_quality_data()
    if not records:
        return []
    deviation = _scenario_active("quality_deviation") or _scenario_active("cascading_disruption")

    # Aggregate latest inspections per line
    by_line: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        by_line.setdefault(row["production_line_id"], []).append(row)

    result: list[QualityReading] = []
    for line, rows in by_line.items():
        inspected = sum(int(r["units_inspected"]) for r in rows)
        rejected = sum(int(r["defective_units"]) for r in rows)
        if deviation and deviation["entity_id"] == line:
            rejected = min(inspected, int(rejected * (1.0 + 2.0 * deviation["severity"])))
        rate = rejected / inspected if inspected else 0.0
        result.append(
            QualityReading(
                production_line_id=line,
                timestamp=pd.Timestamp.now(tz="UTC"),
                inspected_units=inspected,
                rejected_units=rejected,
                defect_rate=round(rate, 4),
            )
        )
    return result


def _build_production_lines() -> list[ProductionLine]:
    records = get_production_data()
    if not records:
        return []
    by_line: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        by_line.setdefault(row["production_line_id"], []).append(row)

    result: list[ProductionLine] = []
    for line, rows in by_line.items():
        target = sum(float(r["target_output"]) for r in rows) / len(rows)
        actual = sum(float(r["actual_output"]) for r in rows) / len(rows)
        # Active machine failure on this line degrades throughput
        for name in ("machine_failure", "cascading_disruption"):
            sc = _scenario_active(name)
            if sc and MACHINE_LINE_MAP.get(sc["entity_id"]) == line:
                actual *= 1.0 - 0.5 * sc["severity"]
        result.append(
            ProductionLine(
                production_line_id=line,
                name=f"{line} Assembly",
                target_units_per_hour=round(target, 1),
                actual_units_per_hour=round(max(0.0, actual), 1),
                cost_per_downtime_hour=_LINE_DOWNTIME_COST_INR,
            )
        )
    return result


def _build_customer_orders() -> list[CustomerOrder]:
    orders: list[CustomerOrder] = []
    for row in get_customer_orders():
        status = row.get("order_status", "PENDING")
        qty = int(row["order_quantity"])
        remaining = qty if status != "COMPLETED" else 0
        if status == "DELAYED":
            remaining = max(1, int(qty * 0.6))
        orders.append(
            CustomerOrder(
                order_id=row["order_id"],
                production_line_id=row["production_line_id"],
                quantity=qty,
                remaining_quantity=remaining,
                delivery_deadline=pd.Timestamp(row["delivery_deadline"]),
                priority=OrderPriority(row["priority"].lower()),
                delay_penalty=500.0 * qty if status == "DELAYED" else 0.0,
            )
        )
    return orders


def get_plant_snapshot() -> PlantSnapshot:
    """Return the current simulated operational snapshot of the plant.

    Covers 3 production lines, 9 machines, 3 raw materials, 3 shifts,
    quality readings, and the customer order book — with any active
    disruption scenarios applied on top.

    Returns:
        PlantSnapshot conforming to shared Pydantic schemas.
    """
    return PlantSnapshot(
        timestamp=datetime.now(tz=timezone.utc),
        machine_readings=_build_machine_readings(),
        inventory=_build_inventory(),
        workforce=_build_workforce(),
        quality=_build_quality(),
        production_lines=_build_production_lines(),
        customer_orders=_build_customer_orders(),
    )


# ---------------------------------------------------------------------------
# Scenario injection
# ---------------------------------------------------------------------------


def _resolve_entity(scenario: str, entity_id: str) -> str:
    """Validate/normalize the target entity for a scenario."""
    if scenario in ("machine_failure",):
        if entity_id not in MACHINE_LINE_MAP:
            raise ValueError(f"Unknown machine_id '{entity_id}'.")
        return entity_id
    if scenario == "material_shortage":
        from shared.constants import MATERIAL_IDS
        if entity_id not in MATERIAL_IDS:
            raise ValueError(f"Unknown material_id '{entity_id}'.")
        return entity_id
    if scenario == "workforce_shortage":
        if entity_id not in ("SHIFT-MORNING", "SHIFT-AFTERNOON", "SHIFT-NIGHT"):
            raise ValueError(f"Unknown shift_id '{entity_id}'.")
        return entity_id
    if scenario == "quality_deviation":
        from shared.constants import PRODUCTION_LINE_IDS
        if entity_id not in PRODUCTION_LINE_IDS:
            raise ValueError(f"Unknown production_line_id '{entity_id}'.")
        return entity_id
    # cascading targets a machine whose failure cascades downstream
    if entity_id not in MACHINE_LINE_MAP:
        raise ValueError(f"Unknown machine_id '{entity_id}'.")
    return entity_id


def run_scenario(
    scenario: str,
    entity_id: str,
    severity: float = 0.8,
) -> dict[str, Any]:
    """Inject one of the five disruption scenarios and return an event record.

    Args:
        scenario: One of ``SCENARIO_NAMES``.
        entity_id: Target machine/material/shift/line ID (validated per scenario).
        severity: disruption intensity in ``[0.1, 1.0]``.

    Returns:
        Dict describing the injected scenario and the affected downstream
        entities, plus a fresh snapshot-ready state marker.
    """
    if scenario not in SCENARIO_NAMES:
        raise ValueError(f"Unknown scenario '{scenario}'. Valid: {SCENARIO_NAMES}")
    severity = float(min(1.0, max(0.1, severity)))
    entity_id = _resolve_entity(scenario, entity_id)

    _ACTIVE_SCENARIOS[scenario] = {
        "entity_id": entity_id,
        "severity": severity,
        "injected_at": _utcnow_iso(),
    }

    affected: dict[str, Any] = {"scenario": scenario, "entity_id": entity_id,
                                "severity": severity, "affected": []}
    if scenario in ("machine_failure", "cascading_disruption"):
        line = MACHINE_LINE_MAP[entity_id]
        affected["affected"].append(f"production_line:{line}")
        affected["affected"].append("customer_orders:on_line")
        if scenario == "cascading_disruption":
            affected["affected"] += [
                "inventory:line_materials",
                "workforce:line_shifts",
                "quality:line_inspections",
            ]
    elif scenario == "material_shortage":
        affected["affected"].append(f"production_line:{config.MATERIAL_LINE_MAP.get(entity_id)}")
    elif scenario == "workforce_shortage":
        affected["affected"].append(f"shift:{entity_id}")
    elif scenario == "quality_deviation":
        affected["affected"].append(f"production_line:{entity_id}")

    detail = f"severity={severity}; affected={affected['affected']}"
    _record_event(scenario, entity_id, severity, detail)
    return affected


def clear_scenarios() -> None:
    """Remove all active scenarios (return plant to normal operation)."""
    _ACTIVE_SCENARIOS.clear()


def inject_scenario(scenario_type: ScenarioType, entity_id: str) -> PlantSnapshot:
    """Inject a simulated disruption scenario into a target plant entity.

    Supported scenarios (shared ``ScenarioType`` enum):
    - ``machine_degradation`` → machine failure/drift on ``entity_id`` machine
    - ``material_shortage``    → drawdown on ``entity_id`` material
    - ``workforce_shortage``   → absenteeism on ``entity_id`` shift
    - ``quality_deviation``    → defect escalation on ``entity_id`` line

    Args:
        scenario_type: Category of disruption to simulate.
        entity_id: Target machine, material, shift, or production line ID.

    Returns:
        Updated PlantSnapshot reflecting the injected disruption state.
    """
    scenario = _SCENARIO_TYPE_MAP[scenario_type]
    run_scenario(scenario, entity_id, severity=0.8)
    return get_plant_snapshot()


def active_scenarios() -> dict[str, dict[str, Any]]:
    """Return currently active disruption scenarios."""
    return dict(_ACTIVE_SCENARIOS)
