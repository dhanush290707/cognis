"""Synthetic data generation pipeline for the Cognis data engine.

Generates seven operational datasets under ``data_engine/datasets/processed/``:

- ``machine_history.csv``      — chronological 5-minute machine telemetry
- ``inventory_data.csv``       — raw material stock snapshots
- ``workforce_data.csv``       — daily employee attendance/assignments
- ``production_data.csv``      — hourly line/machine output records
- ``quality_data.csv``         — periodic quality inspections
- ``maintenance_data.csv``     — preventive & corrective maintenance events
- ``customer_orders.csv``      — customer order book

Machine telemetry is synthetic but calibrated against the UCI AI4I 2020
Predictive Maintenance dataset (``datasets/raw/ai4i2020.csv``) which is used
as a *reference* for realistic machine operating envelopes — the AI4I file
does not contain the requested chronological sensor fields, so temporal
columns are simulated rather than copied. ``failure_within_60min`` is derived
strictly from simulated future failure events in ``(t, t + 60 min]`` — never
from instantaneous feature thresholds — to avoid trivial label leakage.

Run with: ``python -m data_engine.generate_data``

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

from data_engine import config
from shared.constants import (
    DEFAULT_PREDICTION_WINDOW_MINUTES,
    MACHINE_IDS,
    MACHINE_LINE_MAP,
    MATERIAL_IDS,
    PRODUCTION_LINE_IDS,
    SHIFT_IDS,
)

MACHINE_HISTORY_COLUMNS = [
    "machine_id",
    "production_line_id",
    "timestamp",
    "temperature_c",
    "vibration_mm_s",
    "operating_hours",
    "hours_since_maintenance",
    "cycle_time_seconds",
    "failure_within_60min",
]

INVENTORY_COLUMNS = [
    "material_id",
    "material_name",
    "available_quantity",
    "consumption_rate_per_hour",
    "reorder_level",
    "supplier_id",
    "expected_restock_hours",
    "inventory_status",
    "timestamp",
]

WORKFORCE_COLUMNS = [
    "employee_id",
    "employee_name",
    "shift_id",
    "department",
    "skill_category",
    "assigned_machine",
    "availability_status",
    "attendance_date",
]

PRODUCTION_COLUMNS = [
    "timestamp",
    "production_id",
    "production_line_id",
    "machine_id",
    "target_output",
    "actual_output",
    "cycle_time_seconds",
    "downtime_minutes",
    "production_status",
]

QUALITY_COLUMNS = [
    "inspection_id",
    "timestamp",
    "machine_id",
    "production_line_id",
    "units_inspected",
    "defective_units",
    "defect_rate",
    "quality_status",
]

MAINTENANCE_COLUMNS = [
    "maintenance_id",
    "machine_id",
    "maintenance_type",
    "maintenance_date",
    "operating_hours_at_maintenance",
    "maintenance_status",
    "failure_history",
    "next_maintenance_due",
]

CUSTOMER_ORDER_COLUMNS = [
    "order_id",
    "customer_id",
    "product_id",
    "production_line_id",
    "order_quantity",
    "priority",
    "order_date",
    "delivery_deadline",
    "order_status",
]


@dataclass(frozen=True)
class _LineBaseline:
    """Nominal healthy operating parameters for each production line."""

    temp_c: float
    vibration_mm_s: float
    cycle_time_seconds: float
    target_units_per_hour: float


_LINE_BASELINES: dict[str, _LineBaseline] = {
    "LINE-A": _LineBaseline(71.5, 2.05, 18.3, 42.0),
    "LINE-B": _LineBaseline(69.5, 1.90, 21.0, 36.0),
    "LINE-C": _LineBaseline(68.0, 1.75, 15.5, 55.0),
}


def _simulate_machine_series(
    machine_id: str,
    production_line_id: str,
    start_time: datetime,
    num_export_steps: int,
    lookahead_steps: int,
    rng: np.random.Generator,
) -> list[dict[str, object]]:
    """Simulate one machine's chronological telemetry and future failures."""
    baseline = _LINE_BASELINES[production_line_id]
    total_steps = num_export_steps + lookahead_steps
    dt_hours = config.MACHINE_STEP_MINUTES / 60.0

    operating_hours = float(rng.uniform(750.0, 2400.0))
    hours_since_maintenance = float(rng.uniform(25.0, 180.0))
    temp_offset = float(rng.normal(0.0, 0.9))
    vib_offset = float(rng.normal(0.0, 0.12))
    cycle_offset = float(rng.normal(0.0, 0.25))

    mode = "normal"  # "normal" | "degrading" | "repair"
    degradation_progress = 0.0
    degradation_rate = 0.0
    failure_threshold = 1.0
    repair_steps_left = 0
    temp_spike_ar = 0.0
    vib_spike_ar = 0.0

    raw_rows: list[dict[str, object]] = []
    failure_timestamps: list[datetime] = []

    for step_idx in range(total_steps):
        current_ts = start_time + timedelta(minutes=step_idx * config.MACHINE_STEP_MINUTES)
        hour_of_day = current_ts.hour + current_ts.minute / 60.0
        diurnal_load = math.sin(2.0 * math.pi * (hour_of_day - 6.0) / 24.0)

        if mode == "repair":
            repair_steps_left -= 1
            temperature_c = max(32.0, baseline.temp_c - 18.0 + float(rng.normal(0.0, 0.8)))
            vibration_mm_s = max(0.05, float(rng.normal(0.25, 0.06)))
            cycle_time_seconds = max(5.0, baseline.cycle_time_seconds + cycle_offset)
            if repair_steps_left <= 0:
                mode = "normal"
                hours_since_maintenance = 0.0
                degradation_progress = 0.0
                temp_spike_ar = 0.0
                vib_spike_ar = 0.0
        else:
            operating_hours += dt_hours
            hours_since_maintenance += dt_hours

            # Occasional non-failing transient load spike (prevents trivial rules)
            temp_spike_ar = 0.65 * temp_spike_ar + float(rng.normal(0.0, 0.45))
            vib_spike_ar = 0.60 * vib_spike_ar + float(rng.normal(0.0, 0.09))
            if mode == "normal" and rng.random() < 0.012:
                temp_spike_ar += float(rng.uniform(3.0, 7.0))
                vib_spike_ar += float(rng.uniform(0.6, 1.4))

            if mode == "normal":
                wear_factor = min(3.5, hours_since_maintenance / 220.0)
                onset_prob = 0.004 + 0.008 * wear_factor
                if rng.random() < onset_prob:
                    mode = "degrading"
                    degradation_progress = 0.05
                    episode_steps = float(rng.integers(18, 55))
                    degradation_rate = 1.0 / episode_steps
                    failure_threshold = float(rng.uniform(0.78, 1.12))
                elif hours_since_maintenance >= 340.0 and rng.random() < 0.04:
                    hours_since_maintenance = 0.0  # scheduled preventive maintenance
            else:
                degradation_progress += degradation_rate * float(rng.uniform(0.8, 1.25))

            wear_drift = 0.007 * min(hours_since_maintenance, 450.0)
            deg_curve = max(0.0, degradation_progress) ** 1.45

            temperature_c = (
                baseline.temp_c
                + temp_offset
                + 1.3 * diurnal_load
                + wear_drift
                + 21.0 * deg_curve
                + temp_spike_ar
                + float(rng.normal(0.0, 0.7))
            )
            vibration_mm_s = max(
                0.2,
                baseline.vibration_mm_s
                + vib_offset
                + 0.0018 * min(hours_since_maintenance, 450.0)
                + 4.8 * (max(0.0, degradation_progress) ** 1.65)
                + vib_spike_ar
                + float(rng.normal(0.0, 0.11)),
            )
            cycle_time_seconds = max(
                5.0,
                baseline.cycle_time_seconds
                + cycle_offset
                + 0.2 * diurnal_load
                + 0.003 * min(hours_since_maintenance, 450.0)
                + 6.2 * deg_curve
                + float(rng.normal(0.0, 0.22)),
            )

            if mode == "degrading":
                if 0.35 <= degradation_progress <= 0.75 and rng.random() < 0.008:
                    mode = "normal"
                    hours_since_maintenance = 0.0
                    degradation_progress = 0.0
                elif (
                    degradation_progress >= failure_threshold
                    or (degradation_progress >= 0.70 and rng.random() < 0.06)
                ):
                    failure_timestamps.append(current_ts)
                    mode = "repair"
                    repair_steps_left = int(rng.integers(6, 13))

        raw_rows.append(
            {
                "machine_id": machine_id,
                "production_line_id": production_line_id,
                "timestamp": current_ts,
                "temperature_c": round(float(temperature_c), 2),
                "vibration_mm_s": round(float(vibration_mm_s), 3),
                "operating_hours": round(operating_hours, 2),
                "hours_since_maintenance": round(hours_since_maintenance, 2),
                "cycle_time_seconds": round(float(cycle_time_seconds), 2),
            }
        )

    # Binary target strictly from future simulated failures in (t, t + 60 min]
    horizon = timedelta(minutes=DEFAULT_PREDICTION_WINDOW_MINUTES)
    export_rows: list[dict[str, object]] = []
    fail_idx = 0
    num_failures = len(failure_timestamps)

    for row in raw_rows[:num_export_steps]:
        ts = row["timestamp"]
        assert isinstance(ts, datetime)
        while fail_idx < num_failures and failure_timestamps[fail_idx] <= ts:
            fail_idx += 1
        occurs_within_60min = (
            1
            if (fail_idx < num_failures and failure_timestamps[fail_idx] <= ts + horizon)
            else 0
        )
        export_rows.append(
            {
                "machine_id": row["machine_id"],
                "production_line_id": row["production_line_id"],
                "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "temperature_c": row["temperature_c"],
                "vibration_mm_s": row["vibration_mm_s"],
                "operating_hours": row["operating_hours"],
                "hours_since_maintenance": row["hours_since_maintenance"],
                "cycle_time_seconds": row["cycle_time_seconds"],
                "failure_within_60min": occurs_within_60min,
            }
        )

    return export_rows


def generate_machine_history(
    output_path: str | Path | None = None,
    num_records: int = 8100,
    seed: int = config.SEED,
) -> Path:
    """Generate the chronological machine telemetry dataset.

    Produces fixed 5-minute readings across all nine machines covering normal
    operation, gradual degradation, transient anomalies, preventive
    maintenance resets, and simulated breakdown events.

    Args:
        output_path: Destination CSV (defaults to ``datasets/processed/machine_history.csv``).
        num_records: Approximate total rows (rounded to per-machine steps).
        seed: Random seed for reproducibility.

    Returns:
        Path to the generated CSV.
    """
    if num_records < len(MACHINE_IDS) * 12:
        raise ValueError("num_records must allow at least 12 steps per machine.")

    rng = np.random.default_rng(seed)
    steps_per_machine = max(12, round(num_records / len(MACHINE_IDS)))
    lookahead_steps = DEFAULT_PREDICTION_WINDOW_MINUTES // config.MACHINE_STEP_MINUTES
    start_time = config.HISTORY_START

    all_rows: list[dict[str, object]] = []
    for machine_id in MACHINE_IDS:
        line_id = MACHINE_LINE_MAP[machine_id]
        all_rows.extend(
            _simulate_machine_series(
                machine_id=machine_id,
                production_line_id=line_id,
                start_time=start_time,
                num_export_steps=steps_per_machine,
                lookahead_steps=lookahead_steps,
                rng=rng,
            )
        )

    df = pd.DataFrame(all_rows, columns=MACHINE_HISTORY_COLUMNS)
    df = df.sort_values(by=["timestamp", "machine_id"], kind="mergesort").reset_index(drop=True)

    target_path = Path(output_path) if output_path else config.MACHINE_HISTORY_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------


def generate_inventory_data(
    production_df: pd.DataFrame,
    output_path: str | Path | None = None,
    seed: int = config.SEED,
) -> Path:
    """Generate hourly inventory snapshots for the three raw materials.

    Consumption scales with observed production activity; periodic supplier
    delays and low-stock shortage scenarios are injected deterministically.
    Quantities are kept non-negative.
    """
    rng = np.random.default_rng(seed + 1)
    Faker.seed(config.SEED + 1)

    # Hourly activity factor per line derived from actual production output
    line_activity = (
        production_df.assign(hour=pd.to_datetime(production_df["timestamp"]).dt.floor("h"))
        .groupby(["hour", "production_line_id"])["actual_output"]
        .sum()
        .reset_index()
    )
    activity_map = {
        (row.hour, row.production_line_id): row.actual_output
        for row in line_activity.itertuples()
    }

    hours = pd.date_range(config.HISTORY_START, periods=72, freq="h", tz="UTC")
    rows: list[dict[str, object]] = []

    # Per-material state carried across hours
    stock = {
        mat: float(rng.uniform(900.0, 1600.0)) for mat in MATERIAL_IDS
    }
    base_consumption = {"MAT-STEEL": 14.0, "MAT-POLYMER": 11.0, "MAT-ELECTRONICS": 9.0}
    delay_left = {mat: 0 for mat in MATERIAL_IDS}

    for hour in hours:
        for material_id in MATERIAL_IDS:
            line_id = config.MATERIAL_LINE_MAP[material_id]
            activity = activity_map.get((hour, line_id), 0.0)
            activity_factor = 0.6 + min(1.6, activity / 120.0) if activity else 1.0

            consumption = base_consumption[material_id] * activity_factor * float(
                rng.normal(1.0, 0.08)
            )
            stock[material_id] = max(0.0, stock[material_id] - consumption)

            # Scheduled supplier delay episodes (~8% of hours per material)
            if delay_left[material_id] <= 0 and rng.random() < 0.08:
                delay_left[material_id] = int(rng.integers(3, 10))
            restock_hours = float(delay_left[material_id]) if delay_left[material_id] > 0 else float(
                rng.uniform(2.0, 8.0)
            )
            if delay_left[material_id] > 0:
                delay_left[material_id] -= 1

            reorder_level = base_consumption[material_id] * 10.0
            if stock[material_id] <= reorder_level * 0.5:
                status = "CRITICAL"
            elif stock[material_id] <= reorder_level:
                status = "LOW"
            else:
                status = "NORMAL"

            # Occasional emergency restock keeps the simulation bounded
            if stock[material_id] < reorder_level * 0.3:
                stock[material_id] += rng.uniform(400.0, 800.0)
                status = "RESTOCKED" if status != "CRITICAL" else status

            rows.append(
                {
                    "material_id": material_id,
                    "material_name": config.MATERIAL_NAMES[material_id],
                    "available_quantity": round(stock[material_id], 1),
                    "consumption_rate_per_hour": round(consumption, 2),
                    "reorder_level": round(reorder_level, 1),
                    "supplier_id": config.SUPPLIER_IDS[
                        MATERIAL_IDS.index(material_id) % len(config.SUPPLIER_IDS)
                    ],
                    "expected_restock_hours": round(restock_hours, 1),
                    "inventory_status": status,
                    "timestamp": hour.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            )

    df = pd.DataFrame(rows, columns=INVENTORY_COLUMNS)
    target_path = Path(output_path) if output_path else config.INVENTORY_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Workforce
# ---------------------------------------------------------------------------


def generate_workforce_data(
    output_path: str | Path | None = None,
    num_employees: int = 36,
    seed: int = config.SEED,
) -> Path:
    """Generate daily workforce attendance records.

    Covers 3 shifts, three departments, skill categories, machine
    assignments consistent with each machine's production line, simulated
    absenteeism, and occasional understaffed shifts.
    """
    rng = np.random.default_rng(seed + 2)
    fake = Faker("en_IN")
    Faker.seed(config.SEED + 2)

    machines_by_line: dict[str, list[str]] = {line: [] for line in PRODUCTION_LINE_IDS}
    for machine_id, line_id in MACHINE_LINE_MAP.items():
        machines_by_line[line_id].append(machine_id)

    employees: list[dict[str, object]] = []
    dept_cycle = list(config.DEPARTMENTS)
    for idx in range(num_employees):
        department = dept_cycle[idx % len(dept_cycle)]
        skills = config.SKILL_CATEGORIES[department]
        shift_id = SHIFT_IDS[idx % len(SHIFT_IDS)]
        # Deterministic line per shift keeps staffing balanced
        line_id = PRODUCTION_LINE_IDS[(idx // len(SHIFT_IDS)) % len(PRODUCTION_LINE_IDS)]
        machine_pool = machines_by_line[line_id]
        assigned_machine = (
            machine_pool[idx % len(machine_pool)]
            if department == "Machine Operator"
            else "ALL"
        )
        employees.append(
            {
                "employee_id": f"EMP-{idx + 1:03d}",
                "employee_name": fake.name(),
                "shift_id": shift_id,
                "department": department,
                "skill_category": skills[idx % len(skills)],
                "assigned_machine": assigned_machine,
                "base_line": line_id,
            }
        )

    days = pd.date_range(config.HISTORY_START.date(), periods=4, freq="D")
    rows: list[dict[str, object]] = []
    for day in days:
        for emp in employees:
            # Base absenteeism ~6%; understaffed-shift episodes raise it
            p_absent = 0.06
            shift_load = (pd.Timestamp(day).day + SHIFT_IDS.index(emp["shift_id"])) % 7
            if shift_load == 0:
                p_absent = 0.22  # simulated shortage window
            status = "ABSENT" if rng.random() < p_absent else "PRESENT"
            rows.append(
                {
                    "employee_id": emp["employee_id"],
                    "employee_name": emp["employee_name"],
                    "shift_id": emp["shift_id"],
                    "department": emp["department"],
                    "skill_category": emp["skill_category"],
                    "assigned_machine": emp["assigned_machine"],
                    "availability_status": status,
                    "attendance_date": day.strftime("%Y-%m-%d"),
                }
            )

    df = pd.DataFrame(rows, columns=WORKFORCE_COLUMNS)
    target_path = Path(output_path) if output_path else config.WORKFORCE_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Production
# ---------------------------------------------------------------------------


def _machine_disruption_windows(machine_df: pd.DataFrame) -> dict[str, pd.DatetimeIndex]:
    """Return timestamps where each machine was in a failure/degradation window.

    Uses ``failure_within_60min == 1`` rows plus rows with elevated vibration
    as proxies for disrupted periods.
    """
    df = machine_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    vib_q80 = df["vibration_mm_s"].quantile(0.8)
    disrupted = df[(df["failure_within_60min"] == 1) | (df["vibration_mm_s"] >= vib_q80)]
    windows: dict[str, pd.DatetimeIndex] = {}
    for machine_id, group in disrupted.groupby("machine_id"):
        windows[machine_id] = pd.DatetimeIndex(group["timestamp"].unique())
    return windows


def generate_production_data(
    machine_df: pd.DataFrame,
    output_path: str | Path | None = None,
    seed: int = config.SEED,
) -> Path:
    """Generate hourly production records for all three lines.

    Output is reduced and downtime recorded when the line's machines are in a
    disruption window derived from ``machine_history.csv``.
    """
    rng = np.random.default_rng(seed + 3)
    windows = _machine_disruption_windows(machine_df)
    # Disrupted hour buckets per machine for fast lookup
    disrupted_hours: dict[str, set[pd.Timestamp]] = {
        m: set(idx.floor("h")) for m, idx in windows.items()
    }

    hours = pd.date_range(config.HISTORY_START, periods=72, freq="h", tz="UTC")
    machines_by_line: dict[str, list[str]] = {line: [] for line in PRODUCTION_LINE_IDS}
    for machine_id, line_id in MACHINE_LINE_MAP.items():
        machines_by_line[line_id].append(machine_id)

    rows: list[dict[str, object]] = []
    prod_counter = 0
    for hour in hours:
        for line_id in PRODUCTION_LINE_IDS:
            baseline = _LINE_BASELINES[line_id]
            line_machines = machines_by_line[line_id]
            # Worst-case machine state drives the line record
            down_machines = [
                m for m in line_machines if hour in disrupted_hours.get(m, set())
            ]
            degraded = any(
                hour in disrupted_hours.get(m, set()) for m in line_machines
            )

            target = baseline.target_units_per_hour * float(rng.normal(1.0, 0.04))
            if down_machines:
                status = "DOWN" if len(down_machines) == len(line_machines) else "DEGRADED"
                downtime = float(rng.uniform(35.0, 55.0))
                output_factor = 0.15 if status == "DOWN" else 0.45
            elif degraded or rng.random() < 0.05:
                status = "DEGRADED" if rng.random() < 0.7 else "MAINTENANCE"
                downtime = float(rng.uniform(5.0, 20.0))
                output_factor = float(rng.uniform(0.6, 0.85))
            else:
                status = "NORMAL"
                downtime = 0.0
                output_factor = float(rng.normal(0.97, 0.05))

            actual = max(0.0, target * output_factor * (1.0 - downtime / 60.0))
            # Average cycle time of the line's machines, inflated under stress
            prod_counter += 1
            rows.append(
                {
                    "timestamp": hour.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "production_id": f"PRD-{prod_counter:04d}",
                    "production_line_id": line_id,
                    "machine_id": down_machines[0] if down_machines else line_machines[0],
                    "target_output": round(target, 1),
                    "actual_output": round(actual, 1),
                    "cycle_time_seconds": round(
                        baseline.cycle_time_seconds * (1.0 + (1.0 - output_factor)), 2
                    ),
                    "downtime_minutes": round(downtime, 1),
                    "production_status": status,
                }
            )

    df = pd.DataFrame(rows, columns=PRODUCTION_COLUMNS)
    target_path = Path(output_path) if output_path else config.PRODUCTION_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Quality
# ---------------------------------------------------------------------------


def generate_quality_data(
    machine_df: pd.DataFrame,
    output_path: str | Path | None = None,
    seed: int = config.SEED,
) -> Path:
    """Generate quality inspection records per machine.

    Defect rates rise when the machine is in a disruption window or shows
    elevated vibration; ``defective_units`` never exceeds ``units_inspected``
    and ``defect_rate`` is computed mathematically.
    """
    rng = np.random.default_rng(seed + 4)
    windows = _machine_disruption_windows(machine_df)

    # Map each machine's disruption timestamps to a set for fast lookup
    window_sets = {m: set(idx) for m, idx in windows.items()}
    machine_ts = {
        m: pd.DatetimeIndex(g["timestamp"].unique())
        for m, g in machine_df.assign(
            timestamp=pd.to_datetime(machine_df["timestamp"], utc=True)
        ).groupby("machine_id")
    }

    # One inspection per machine per 8-hour bucket
    buckets = pd.date_range(config.HISTORY_START, periods=9, freq="8h", tz="UTC")
    rows: list[dict[str, object]] = []
    insp_counter = 0

    for machine_id in MACHINE_IDS:
        line_id = MACHINE_LINE_MAP[machine_id]
        ts_index = machine_ts[machine_id]
        disrupted_set = window_sets.get(machine_id, set())
        for bucket in buckets:
            # Telemetry rows inside this bucket for the machine
            mask = (ts_index >= bucket) & (ts_index < bucket + pd.Timedelta(hours=8))
            bucket_ts = ts_index[mask]
            if len(bucket_ts) == 0:
                continue
            is_disrupted = any(ts in disrupted_set for ts in bucket_ts)

            units = int(rng.integers(40, 160))
            if is_disrupted:
                defect_rate = float(np.clip(rng.normal(0.085, 0.03), 0.02, 0.30))
            else:
                defect_rate = float(np.clip(rng.normal(0.018, 0.008), 0.0, 0.08))
            defective = min(units, int(round(units * defect_rate)))
            defect_rate = defective / units if units else 0.0

            if defect_rate >= 0.08:
                status = "CRITICAL"
            elif defect_rate >= 0.03:
                status = "WARNING"
            else:
                status = "NORMAL"

            insp_counter += 1
            rows.append(
                {
                    "inspection_id": f"INS-{insp_counter:04d}",
                    "timestamp": bucket.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "machine_id": machine_id,
                    "production_line_id": line_id,
                    "units_inspected": units,
                    "defective_units": defective,
                    "defect_rate": round(defect_rate, 4),
                    "quality_status": status,
                }
            )

    df = pd.DataFrame(rows, columns=QUALITY_COLUMNS)
    target_path = Path(output_path) if output_path else config.QUALITY_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------


def generate_maintenance_data(
    machine_df: pd.DataFrame,
    output_path: str | Path | None = None,
    seed: int = config.SEED,
) -> Path:
    """Generate preventive and corrective maintenance records per machine.

    Corrective events are anchored to simulated failure windows in
    ``machine_history.csv``; some records are intentionally overdue relative
    to the dataset end timestamp.
    """
    rng = np.random.default_rng(seed + 5)
    mh = machine_df.copy()
    mh["timestamp"] = pd.to_datetime(mh["timestamp"], utc=True)

    failure_times = (
        mh[mh["failure_within_60min"] == 1]
        .groupby("machine_id")["timestamp"]
        .apply(lambda s: list(s))
        .to_dict()
    )
    last_hours = mh.groupby("machine_id")["operating_hours"].max().to_dict()
    last_ts = mh["timestamp"].max()

    rows: list[dict[str, object]] = []
    maint_counter = 0
    for machine_id in MACHINE_IDS:
        # Preventive maintenance every ~250 operating hours
        n_preventive = 3
        base_hours = float(rng.uniform(200.0, 600.0))
        for i in range(n_preventive):
            oh_at = base_hours + i * 250.0
            maint_date = config.HISTORY_START + timedelta(
                hours=float(rng.uniform(0, 70))
            )
            maint_counter += 1
            rows.append(
                {
                    "maintenance_id": f"MNT-{maint_counter:04d}",
                    "machine_id": machine_id,
                    "maintenance_type": "PREVENTIVE",
                    "maintenance_date": maint_date.strftime("%Y-%m-%d"),
                    "operating_hours_at_maintenance": round(oh_at, 1),
                    "maintenance_status": "COMPLETED",
                    "failure_history": "None",
                    "next_maintenance_due": "",
                }
            )

        # Corrective maintenance tied to simulated failures
        for fail_ts in failure_times.get(machine_id, []):
            maint_counter += 1
            rows.append(
                {
                    "maintenance_id": f"MNT-{maint_counter:04d}",
                    "machine_id": machine_id,
                    "maintenance_type": "CORRECTIVE",
                    "maintenance_date": (fail_ts + timedelta(hours=2)).strftime("%Y-%m-%d"),
                    "operating_hours_at_maintenance": round(
                        float(last_hours.get(machine_id, 0.0)), 1
                    ),
                    "maintenance_status": "COMPLETED",
                    "failure_history": "failure_within_60min event",
                    "next_maintenance_due": "",
                }
            )

        # One intentionally overdue scheduled maintenance per machine
        maint_counter += 1
        overdue_due = (last_ts - timedelta(days=int(rng.integers(1, 4)))).strftime("%Y-%m-%d")
        rows.append(
            {
                "maintenance_id": f"MNT-{maint_counter:04d}",
                "machine_id": machine_id,
                "maintenance_type": "PREVENTIVE",
                "maintenance_date": "",
                "operating_hours_at_maintenance": "",
                "maintenance_status": "OVERDUE",
                "failure_history": "None",
                "next_maintenance_due": overdue_due,
            }
        )

    # Fill next_maintenance_due for completed records: +250h mapped to a date
    df = pd.DataFrame(rows, columns=MAINTENANCE_COLUMNS)
    completed = df["maintenance_status"] == "COMPLETED"
    df.loc[completed, "next_maintenance_due"] = (
        pd.to_datetime(df.loc[completed, "maintenance_date"]) + pd.Timedelta(days=21)
    ).dt.strftime("%Y-%m-%d")

    target_path = Path(output_path) if output_path else config.MAINTENANCE_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Customer orders
# ---------------------------------------------------------------------------


def generate_customer_orders(
    production_df: pd.DataFrame,
    output_path: str | Path | None = None,
    num_orders: int = 24,
    seed: int = config.SEED,
) -> Path:
    """Generate the customer order book.

    Orders are distributed across lines and priorities; orders on lines that
    experienced production downtime are marked ``DELAYED``.
    """
    rng = np.random.default_rng(seed + 6)
    Faker.seed(config.SEED + 6)

    disrupted_lines = set(
        production_df.loc[production_df["production_status"].isin(["DOWN", "DEGRADED"]),
                          "production_line_id"].unique()
    )
    products = ["AX-100 Housing", "BX-200 Gear Assembly", "CX-300 Control Board"]

    rows: list[dict[str, object]] = []
    for i in range(num_orders):
        line_id = PRODUCTION_LINE_IDS[i % len(PRODUCTION_LINE_IDS)]
        order_date = config.HISTORY_START + timedelta(days=int(rng.integers(0, 3)))
        deadline = order_date + timedelta(days=int(rng.integers(4, 14)))
        priority = ["LOW", "MEDIUM", "HIGH", "HIGH", "CRITICAL"][i % 5]
        disrupted = line_id in disrupted_lines and rng.random() < 0.6
        status = "DELAYED" if disrupted else (
            "IN_PROGRESS" if i % 3 == 0 else ("PENDING" if i % 3 == 1 else "COMPLETED")
        )
        rows.append(
            {
                "order_id": f"ORD-{i + 1:03d}",
                "customer_id": f"CUST-{int(rng.integers(100, 999))}",
                "product_id": products[i % len(products)],
                "production_line_id": line_id,
                "order_quantity": int(rng.integers(50, 500)),
                "priority": priority,
                "order_date": order_date.strftime("%Y-%m-%d"),
                "delivery_deadline": deadline.strftime("%Y-%m-%d"),
                "order_status": status,
            }
        )

    df = pd.DataFrame(rows, columns=CUSTOMER_ORDER_COLUMNS)
    target_path = Path(output_path) if output_path else config.CUSTOMER_ORDERS_CSV
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


# ---------------------------------------------------------------------------
# Pipeline entry point
# ---------------------------------------------------------------------------


def load_processed(name: str) -> pd.DataFrame:
    """Load a generated processed dataset by key (see ``config.DATASET_FILES``)."""
    return pd.read_csv(config.DATASET_FILES[name])


def generate_all() -> dict[str, pd.DataFrame]:
    """Generate all seven datasets, write CSVs, and return the DataFrames."""
    machine_path = generate_machine_history()
    machine_df = pd.read_csv(machine_path)

    production_path = generate_production_data(machine_df)
    production_df = pd.read_csv(production_path)

    generated = {
        "machine_history": machine_df,
        "production_data": production_df,
        "inventory_data": pd.read_csv(generate_inventory_data(production_df)),
        "workforce_data": pd.read_csv(generate_workforce_data()),
        "quality_data": pd.read_csv(generate_quality_data(machine_df)),
        "maintenance_data": pd.read_csv(generate_maintenance_data(machine_df)),
        "customer_orders": pd.read_csv(generate_customer_orders(production_df)),
    }
    return generated


def _print_summary(generated: dict[str, pd.DataFrame]) -> None:
    """Print record counts, locations, label distribution, and topology."""
    print("\n=== Cognis Data Engine — Generation Summary ===")
    for name, df in generated.items():
        path = config.DATASET_FILES[name]
        print(f"{name:18s} rows={len(df):5d}  cols={df.shape[1]}  -> {path}")

    mh = generated["machine_history"]
    print(f"\nMachines:        {mh['machine_id'].nunique()} ({', '.join(MACHINE_IDS)})")
    print(f"Production lines:{mh['production_line_id'].nunique()} ({', '.join(PRODUCTION_LINE_IDS)})")
    label_dist = mh["failure_within_60min"].value_counts().sort_index()
    print("failure_within_60min distribution:")
    for label, count in label_dist.items():
        print(f"  {int(label)}: {count} ({count / len(mh):.2%})")
    print(f"Missing values (machine_history): {int(mh.isna().sum().sum())}")


if __name__ == "__main__":
    datasets = generate_all()
    _print_summary(datasets)
