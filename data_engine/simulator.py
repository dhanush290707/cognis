"""Live plant telemetry simulator and disruption scenario injector.

Builds :class:`shared.schemas.PlantSnapshot` objects from the processed
datasets exposed by :mod:`data_engine.data_loader`, maintains a contiguous
5-minute telemetry history buffer for trailing AI Engine windows, and supports
five disruption scenarios:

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

import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from data_engine import config
from data_engine.data_loader import (
    get_customer_orders,
    get_inventory_data,
    get_machine_data,
    get_production_data,
    get_quality_data,
    get_workforce_data,
)
from shared.constants import MACHINE_IDS, MACHINE_LINE_MAP, MATERIAL_IDS, PRODUCTION_LINE_IDS, SHIFT_IDS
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
# Scenario & simulation advancement state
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
_AUTO_STEP_MIN_INTERVAL_SECONDS = 1.5
_MAX_BUFFER_STEPS = 72  # 72 * 5 min = 6 hours across 9 machines (648 rows max)

_BASELINE_MACHINES_CACHE: list[dict[str, Any]] | None = None
_BASE_LAST_TS: pd.Timestamp | None = None
_SIM_STEP: int = 0
_LAST_AUTO_STEP_MONOTONIC: float = 0.0
_LIVE_MACHINE_HISTORY: list[dict[str, Any]] = []
_LIVE_QUALITY_HISTORY: list[QualityReading] = []


def _utcnow_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_processed_datasets() -> None:
    """Lazily generate synthetic processed CSVs if any are missing on disk."""
    missing = [path for path in config.DATASET_FILES.values() if not Path(path).exists()]
    if missing:
        from data_engine.generate_data import generate_all

        generate_all()


def _load_baseline_machines() -> list[dict[str, Any]]:
    """Return latest processed machine row per machine_id and seed trailing history."""
    global _BASELINE_MACHINES_CACHE, _BASE_LAST_TS
    _ensure_processed_datasets()
    if _BASELINE_MACHINES_CACHE is not None and _BASE_LAST_TS is not None:
        return _BASELINE_MACHINES_CACHE

    df = get_machine_data(limit=max(270, len(MACHINE_IDS) * 30))
    if not df:
        return []

    frame = pd.DataFrame(df)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.sort_values(["timestamp", "machine_id"], kind="mergesort").reset_index(drop=True)
    _BASE_LAST_TS = pd.Timestamp(frame["timestamp"].max())

    # Seed contiguous machine history buffer from the processed CSV tail
    if not _LIVE_MACHINE_HISTORY:
        _LIVE_MACHINE_HISTORY.extend(frame.to_dict("records"))

    latest = frame.groupby("machine_id", sort=False).tail(1).to_dict("records")
    # Preserve canonical machine ordering
    by_id = {row["machine_id"]: row for row in latest}
    _BASELINE_MACHINES_CACHE = [by_id[mid] for mid in MACHINE_IDS if mid in by_id]
    return _BASELINE_MACHINES_CACHE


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


def _current_sim_timestamp() -> pd.Timestamp:
    """Return the monotonic 5-minute simulated clock anchored cleanly to history."""
    _load_baseline_machines()
    base = _BASE_LAST_TS or pd.Timestamp.now(tz="UTC")
    return base + pd.Timedelta(minutes=config.MACHINE_STEP_MINUTES * _SIM_STEP)


def _advance_step_if_due() -> None:
    """Advance simulation by one 5-minute step when enough wall-clock time has elapsed.

    Burst API requests within 1.5s (e.g. concurrent dashboard + machines + alerts fetch)
    observe a consistent snapshot timestamp, while periodic refreshes advance readings.
    """
    global _SIM_STEP, _LAST_AUTO_STEP_MONOTONIC
    now_mono = time.monotonic()
    if _LAST_AUTO_STEP_MONOTONIC == 0.0:
        _LAST_AUTO_STEP_MONOTONIC = now_mono
        return
    if (now_mono - _LAST_AUTO_STEP_MONOTONIC) >= _AUTO_STEP_MIN_INTERVAL_SECONDS:
        _SIM_STEP += 1
        _LAST_AUTO_STEP_MONOTONIC = now_mono


def step_simulation(steps: int = 1) -> PlantSnapshot:
    """Explicitly advance simulation clock by ``steps`` 5-minute intervals and build snapshot."""
    global _SIM_STEP, _LAST_AUTO_STEP_MONOTONIC
    _SIM_STEP += max(1, int(steps))
    _LAST_AUTO_STEP_MONOTONIC = time.monotonic()
    return _build_snapshot_for_current_step()


def reset_simulation() -> None:
    """Reset active scenarios and simulation buffers back to baseline step 0."""
    global _SIM_STEP, _LAST_AUTO_STEP_MONOTONIC, _BASELINE_MACHINES_CACHE, _BASE_LAST_TS
    _ACTIVE_SCENARIOS.clear()
    _SIM_STEP = 0
    _LAST_AUTO_STEP_MONOTONIC = 0.0
    _LIVE_MACHINE_HISTORY.clear()
    _LIVE_QUALITY_HISTORY.clear()
    _BASELINE_MACHINES_CACHE = None
    _BASE_LAST_TS = None


# ---------------------------------------------------------------------------
# Snapshot construction
# ---------------------------------------------------------------------------


def _machine_status(
    machine_id: str,
    temp_c: float,
    vib_mm_s: float,
    hours_since_maint: float,
    row_failing: bool,
) -> MachineStatus:
    """Derive MachineStatus from current simulated telemetry + active scenarios."""
    for name in ("machine_failure", "cascading_disruption"):
        sc = _scenario_active(name)
        if sc and sc["entity_id"] == machine_id:
            return MachineStatus.DOWN if sc["severity"] >= 0.7 else MachineStatus.CRITICAL

    if temp_c < 58.0 and vib_mm_s < 0.75:
        return MachineStatus.MAINTENANCE

    if row_failing or vib_mm_s >= 5.5 or temp_c >= 90.0:
        return MachineStatus.CRITICAL
    if vib_mm_s >= 3.8 or temp_c >= 83.0 or hours_since_maint >= 300.0:
        return MachineStatus.DEGRADED
    return MachineStatus.OPERATIONAL


def _record_machine_history(readings: list[MachineReading]) -> None:
    """Append newly simulated machine readings into the contiguous live buffer."""
    _load_baseline_machines()
    existing_keys = {
        (r["machine_id"], pd.Timestamp(r["timestamp"]).isoformat())
        for r in _LIVE_MACHINE_HISTORY[-(len(MACHINE_IDS) * 10):]
    }
    for m in readings:
        ts = pd.Timestamp(m.timestamp).tz_convert("UTC") if pd.Timestamp(m.timestamp).tzinfo else pd.Timestamp(m.timestamp, tz="UTC")
        key = (m.machine_id, ts.isoformat())
        if key in existing_keys:
            continue
        _LIVE_MACHINE_HISTORY.append(
            {
                "machine_id": m.machine_id,
                "production_line_id": m.production_line_id,
                "timestamp": ts,
                "temperature_c": m.temperature_c,
                "vibration_mm_s": m.vibration_mm_s,
                "operating_hours": m.operating_hours,
                "hours_since_maintenance": m.hours_since_maintenance,
                "cycle_time_seconds": m.cycle_time_seconds,
                "failure_within_60min": 0,
            }
        )
    max_rows = len(MACHINE_IDS) * _MAX_BUFFER_STEPS
    if len(_LIVE_MACHINE_HISTORY) > max_rows:
        del _LIVE_MACHINE_HISTORY[:-max_rows]


def _build_machine_readings() -> list[MachineReading]:
    base_rows = _load_baseline_machines()
    if not base_rows:
        return []

    sim_ts = _current_sim_timestamp()
    dt_hours = (config.MACHINE_STEP_MINUTES / 60.0) * _SIM_STEP
    rng = np.random.default_rng(config.SEED + _SIM_STEP)

    readings: list[MachineReading] = []
    for idx, row in enumerate(base_rows):
        machine_id = row["machine_id"]
        temp = float(row["temperature_c"])
        vib = float(row["vibration_mm_s"])
        op_hours = float(row["operating_hours"]) + dt_hours
        hrs_maint = float(row["hours_since_maintenance"]) + dt_hours
        cyc = float(row["cycle_time_seconds"])
        row_failing = int(row.get("failure_within_60min") or 0) == 1

        # Apply smooth deterministic micro-variation across live simulation steps
        if _SIM_STEP > 0:
            phase = (_SIM_STEP * 0.45) + idx * 0.7
            # Recover machines that started step 0 in cooldown/repair state after 1 step
            if temp < 58.0 and vib < 0.75:
                temp = 70.5 + float(rng.normal(0.0, 0.35))
                vib = 1.95 + float(rng.normal(0.0, 0.08))
                hrs_maint = dt_hours
            else:
                temp += 0.45 * math.sin(phase) + float(rng.normal(0.0, 0.25))
                vib = max(0.3, vib + 0.08 * math.cos(phase) + float(rng.normal(0.0, 0.04)))
                cyc = max(5.0, cyc + 0.12 * math.sin(phase))

        # Apply machine degradation / failure scenario directly to numeric telemetry features
        # so Random Forest and Isolation Forest models observe physically consistent degradation.
        for name in ("machine_failure", "cascading_disruption"):
            sc = _scenario_active(name)
            if sc and sc["entity_id"] == machine_id:
                sev = float(sc["severity"])
                temp = max(temp, 72.5 + 24.0 * sev)
                vib = max(vib, 2.2 + 5.2 * (sev ** 1.35))
                cyc = max(cyc, cyc * (1.0 + 0.36 * sev))
                hrs_maint = max(hrs_maint, 280.0 + 170.0 * sev)

        temp = round(float(temp), 2)
        vib = round(float(vib), 3)
        op_hours = round(float(op_hours), 2)
        hrs_maint = round(float(hrs_maint), 2)
        cyc = round(float(cyc), 2)

        readings.append(
            MachineReading(
                machine_id=machine_id,
                production_line_id=row["production_line_id"],
                timestamp=sim_ts.to_pydatetime(),
                temperature_c=temp,
                vibration_mm_s=vib,
                operating_hours=op_hours,
                hours_since_maintenance=hrs_maint,
                cycle_time_seconds=cyc,
                machine_status=_machine_status(machine_id, temp, vib, hrs_maint, row_failing),
            )
        )

    _record_machine_history(readings)
    return readings


def _build_inventory() -> list[InventoryStatus]:
    _ensure_processed_datasets()
    items: list[InventoryStatus] = []
    shortage = _scenario_active("material_shortage") or _scenario_active("cascading_disruption")
    for row in get_inventory_data():
        qty = float(row["available_quantity"])
        consumption = float(row["consumption_rate_per_hour"])
        eta = float(row["expected_restock_hours"])
        min_level = float(row["reorder_level"])

        # Smooth hourly drawdown on advancing simulation ticks
        if _SIM_STEP > 0 and consumption > 0:
            drawdown = consumption * (config.MACHINE_STEP_MINUTES / 60.0) * _SIM_STEP
            qty = max(min_level * 0.25, qty - drawdown)

        if shortage and (
            row["material_id"] == shortage["entity_id"]
            or config.MATERIAL_LINE_MAP.get(row["material_id"]) == shortage["entity_id"]
        ):
            sev = float(shortage["severity"])
            eta = max(eta, 6.0 + 18.0 * sev)
            # Ensure depletion triggers stockout risk before supplier restock ETA
            target_supply_limit = consumption * eta * max(0.2, 0.85 - 0.55 * sev)
            target_min_limit = min_level * max(0.15, 1.05 - 0.75 * sev)
            qty = max(0.0, min(qty * (1.0 - 0.82 * sev), target_supply_limit, target_min_limit))

        items.append(
            InventoryStatus(
                material_id=row["material_id"],
                production_line_id=config.MATERIAL_LINE_MAP.get(row["material_id"], "LINE-A"),
                available_quantity=round(qty, 1),
                hourly_consumption=round(consumption, 2),
                replenishment_eta_hours=round(eta, 1),
                minimum_stock_level=round(min_level, 1),
            )
        )
    return items


def _build_workforce() -> list[WorkforceStatus]:
    """Aggregate latest-day attendance into per-shift, per-line staffing."""
    _ensure_processed_datasets()
    records = get_workforce_data()
    if not records:
        return []
    shortage = _scenario_active("workforce_shortage") or _scenario_active("cascading_disruption")

    # workforce_data.csv assigns 12 employees per shift across 3 lines (~4 per shift-line):
    # - assigned_machine in MACHINE_LINE_MAP counts directly on that machine's line
    # - assigned_machine == "ALL" (shared technicians/inspectors) apportions evenly across the 3 lines
    num_lines = max(1, len(PRODUCTION_LINE_IDS))
    result: list[WorkforceStatus] = []
    for shift in SHIFT_IDS:
        shift_emps = [e for e in records if e["shift_id"] == shift]
        present_shared = sum(
            1
            for e in shift_emps
            if e["availability_status"] == "PRESENT" and e["assigned_machine"] not in MACHINE_LINE_MAP
        )
        total_shared = sum(
            1 for e in shift_emps if e["assigned_machine"] not in MACHINE_LINE_MAP
        )

        for line in PRODUCTION_LINE_IDS:
            present_dedicated = sum(
                1
                for e in shift_emps
                if e["availability_status"] == "PRESENT"
                and MACHINE_LINE_MAP.get(e["assigned_machine"]) == line
            )
            total_dedicated = sum(
                1 for e in shift_emps if MACHINE_LINE_MAP.get(e["assigned_machine"]) == line
            )
            required = max(1, total_dedicated + round(total_shared / num_lines))
            available = max(0, present_dedicated + round(present_shared / num_lines))

            if shortage and (shortage["entity_id"] == shift or shortage["entity_id"] == line):
                sev = float(shortage["severity"])
                available = max(0, int(math.floor(available * (1.0 - 0.65 * sev))))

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
    _ensure_processed_datasets()
    records = get_quality_data()
    if not records:
        return []
    deviation = _scenario_active("quality_deviation") or _scenario_active("cascading_disruption")
    sim_ts = _current_sim_timestamp().to_pydatetime()

    by_line: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        by_line.setdefault(row["production_line_id"], []).append(row)

    result: list[QualityReading] = []
    for line, rows in by_line.items():
        inspected = sum(int(r["units_inspected"]) for r in rows)
        rejected = sum(int(r["defective_units"]) for r in rows)
        if deviation and (
            deviation["entity_id"] == line
            or MACHINE_LINE_MAP.get(deviation["entity_id"]) == line
        ):
            sev = float(deviation["severity"])
            rejected = min(
                inspected,
                max(
                    int(rejected * (1.0 + 2.2 * sev)),
                    rejected + max(4, int(round(inspected * 0.08 * sev))),
                ),
            )
        rate = rejected / inspected if inspected else 0.0
        reading = QualityReading(
            production_line_id=line,
            timestamp=sim_ts,
            inspected_units=inspected,
            rejected_units=rejected,
            defect_rate=round(rate, 4),
        )
        result.append(reading)

    # Record quality history without duplicate timestamps
    known_ts = {(q.production_line_id, q.timestamp) for q in _LIVE_QUALITY_HISTORY[-30:]}
    for q in result:
        if (q.production_line_id, q.timestamp) not in known_ts:
            _LIVE_QUALITY_HISTORY.append(q)
    if len(_LIVE_QUALITY_HISTORY) > 90:
        del _LIVE_QUALITY_HISTORY[:-90]

    return result


def _build_production_lines() -> list[ProductionLine]:
    _ensure_processed_datasets()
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

        for name in ("machine_failure", "cascading_disruption"):
            sc = _scenario_active(name)
            if sc and MACHINE_LINE_MAP.get(sc["entity_id"]) == line:
                actual *= 1.0 - 0.5 * float(sc["severity"])

        mat_sc = _scenario_active("material_shortage")
        if mat_sc and config.MATERIAL_LINE_MAP.get(mat_sc["entity_id"]) == line:
            actual *= 1.0 - 0.35 * float(mat_sc["severity"])

        wf_sc = _scenario_active("workforce_shortage")
        if wf_sc and (wf_sc["entity_id"] == line or wf_sc["entity_id"] in SHIFT_IDS):
            actual *= 1.0 - 0.25 * float(wf_sc["severity"])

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
    _ensure_processed_datasets()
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


def _build_snapshot_for_current_step() -> PlantSnapshot:
    sim_ts = _current_sim_timestamp().to_pydatetime()
    return PlantSnapshot(
        timestamp=sim_ts,
        machine_readings=_build_machine_readings(),
        inventory=_build_inventory(),
        workforce=_build_workforce(),
        quality=_build_quality(),
        production_lines=_build_production_lines(),
        customer_orders=_build_customer_orders(),
    )


def get_plant_snapshot() -> PlantSnapshot:
    """Return the current simulated operational snapshot of the plant.

    Covers 3 production lines, 9 machines, 3 raw materials, 3 shifts,
    quality readings, and the customer order book — with any active
    disruption scenarios applied on top.

    Returns:
        PlantSnapshot conforming to shared Pydantic schemas.
    """
    _advance_step_if_due()
    return _build_snapshot_for_current_step()


def get_simulated_machine_history(limit: int = 270) -> pd.DataFrame:
    """Return contiguous 5-minute historical machine telemetry aligned with snapshots."""
    _load_baseline_machines()
    if not _LIVE_MACHINE_HISTORY:
        return pd.DataFrame()
    tail = _LIVE_MACHINE_HISTORY[-limit:] if limit > 0 else list(_LIVE_MACHINE_HISTORY)
    return pd.DataFrame(tail)


def get_simulated_quality_history(limit: int = 90) -> list[QualityReading]:
    """Return recent simulated QualityReading entries accumulated across steps."""
    if not _LIVE_QUALITY_HISTORY:
        _build_quality()
    return list(_LIVE_QUALITY_HISTORY[-limit:]) if limit > 0 else list(_LIVE_QUALITY_HISTORY)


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
        if entity_id not in MATERIAL_IDS:
            raise ValueError(f"Unknown material_id '{entity_id}'.")
        return entity_id
    if scenario == "workforce_shortage":
        if entity_id not in SHIFT_IDS:
            raise ValueError(f"Unknown shift_id '{entity_id}'.")
        return entity_id
    if scenario == "quality_deviation":
        if entity_id not in PRODUCTION_LINE_IDS:
            raise ValueError(f"Unknown production_line_id '{entity_id}'.")
        return entity_id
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
        severity: Disruption intensity in ``[0.1, 1.0]``.

    Returns:
        Dict describing the injected scenario and the affected downstream entities.
    """
    _ensure_processed_datasets()
    if scenario not in SCENARIO_NAMES:
        raise ValueError(f"Unknown scenario '{scenario}'. Valid: {SCENARIO_NAMES}")
    severity = float(min(1.0, max(0.1, severity)))
    entity_id = _resolve_entity(scenario, entity_id)

    _ACTIVE_SCENARIOS[scenario] = {
        "entity_id": entity_id,
        "severity": severity,
        "injected_at": _utcnow_iso(),
    }

    affected: dict[str, Any] = {
        "scenario": scenario,
        "entity_id": entity_id,
        "severity": severity,
        "affected": [],
    }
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


def inject_scenario(
    scenario_type: ScenarioType,
    entity_id: str,
    severity: float = 0.8,
) -> PlantSnapshot:
    """Inject a simulated disruption scenario into a target plant entity.

    Args:
        scenario_type: Category of disruption to simulate.
        entity_id: Target machine, material, shift, or production line ID.
        severity: Disruption intensity in ``[0.1, 1.0]``.

    Returns:
        Updated PlantSnapshot reflecting the injected disruption state.
    """
    scenario = _SCENARIO_TYPE_MAP[scenario_type]
    run_scenario(scenario, entity_id, severity=severity)
    return step_simulation(1)


def active_scenarios() -> dict[str, dict[str, Any]]:
    """Return currently active disruption scenarios."""
    return dict(_ACTIVE_SCENARIOS)
