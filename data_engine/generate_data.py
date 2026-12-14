"""Synthetic historical machine dataset generator for Cognis.

Generates chronological telemetry across the nine monitored machines covering
normal operation, gradual degradation episodes, preventive maintenance resets,
and simulated breakdown events, saving ``data_engine/datasets/machine_history.csv``.

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from shared.constants import (
    DEFAULT_PREDICTION_WINDOW_MINUTES,
    MACHINE_HISTORY_COLUMNS,
    MACHINE_IDS,
    MACHINE_LINE_MAP,
    ML_TARGET_COLUMN,
)

DEFAULT_DATASET_PATH = (
    Path(__file__).resolve().parent / "datasets" / "machine_history.csv"
)
STEP_MINUTES = 5


@dataclass(frozen=True)
class _LineBaseline:
    """Nominal healthy operating parameters for each production line."""

    temp_c: float
    vibration_mm_s: float
    cycle_time_seconds: float


_LINE_BASELINES: dict[str, _LineBaseline] = {
    "LINE-A": _LineBaseline(temp_c=71.5, vibration_mm_s=2.05, cycle_time_seconds=18.3),
    "LINE-B": _LineBaseline(temp_c=69.5, vibration_mm_s=1.90, cycle_time_seconds=21.0),
    "LINE-C": _LineBaseline(temp_c=68.0, vibration_mm_s=1.75, cycle_time_seconds=15.5),
}


def _simulate_machine_series(
    machine_id: str,
    production_line_id: str,
    start_time: datetime,
    num_export_steps: int,
    lookahead_steps: int,
    rng: np.random.Generator,
) -> list[dict[str, object]]:
    """Simulate a single machine's chronological telemetry and future failure events."""
    baseline = _LINE_BASELINES[production_line_id]
    total_steps = num_export_steps + lookahead_steps
    dt_hours = STEP_MINUTES / 60.0

    # Machine-specific offsets so every unit has realistic operating history
    operating_hours = float(rng.uniform(750.0, 2400.0))
    hours_since_maintenance = float(rng.uniform(25.0, 180.0))
    temp_offset = float(rng.normal(0.0, 0.9))
    vib_offset = float(rng.normal(0.0, 0.12))
    cycle_offset = float(rng.normal(0.0, 0.25))

    # Latent physical state variables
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
        current_ts = start_time + timedelta(minutes=step_idx * STEP_MINUTES)
        # Diurnal ambient / shift load oscillation
        hour_of_day = current_ts.hour + current_ts.minute / 60.0
        diurnal_load = math.sin(2.0 * math.pi * (hour_of_day - 6.0) / 24.0)

        if mode == "repair":
            # Machine is offline undergoing repair; sensors cool toward ambient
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

            # Occasional non-failing transient load spike (prevents trivial threshold rules)
            temp_spike_ar = 0.65 * temp_spike_ar + float(rng.normal(0.0, 0.45))
            vib_spike_ar = 0.60 * vib_spike_ar + float(rng.normal(0.0, 0.09))
            if mode == "normal" and rng.random() < 0.012:
                temp_spike_ar += float(rng.uniform(3.0, 7.0))
                vib_spike_ar += float(rng.uniform(0.6, 1.4))

            if mode == "normal":
                # Hazard of entering gradual degradation grows with hours since maintenance
                wear_factor = min(3.5, hours_since_maintenance / 220.0)
                onset_prob = 0.004 + 0.008 * wear_factor

                if rng.random() < onset_prob:
                    mode = "degrading"
                    degradation_progress = 0.05
                    # Degradation lasts ~90 to 270 minutes (18 to 54 steps)
                    episode_steps = float(rng.integers(18, 55))
                    degradation_rate = 1.0 / episode_steps
                    # Stochastic per-episode failure tolerance
                    failure_threshold = float(rng.uniform(0.78, 1.12))
                elif hours_since_maintenance >= 340.0 and rng.random() < 0.04:
                    # Scheduled preventive maintenance resets wear without failure
                    hours_since_maintenance = 0.0
            else:
                # Advance gradual degradation nonlinearly with stochastic jitter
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

            # Determine if an actual breakdown/failure event happens at this step
            if mode == "degrading":
                # Small chance of preventive intervention before failure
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

    # Derive binary target strictly from future simulated failure events in (t, t + 60 min]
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
                ML_TARGET_COLUMN: occurs_within_60min,
            }
        )

    return export_rows


def generate_training_data(
    num_records: int = 7560,
    seed: int = 42,
    output_path: str | Path | None = None,
) -> Path:
    """Generate synthetic chronological machine telemetry for ML training.

    Produces fixed 5-minute chronological readings across all nine machines,
    covering normal operation, gradual degradation episodes, preventive maintenance,
    and simulated breakdown events. The binary target ``failure_within_60min`` is
    derived strictly from whether a simulated machine failure occurs in ``(t, t + 60 min]``.

    Args:
        num_records: Approximate total number of records across all 9 machines
            (rounded cleanly to complete per-machine chronological steps).
        seed: Random seed for reproducible synthetic generation.
        output_path: Optional destination CSV path (defaults to
            ``data_engine/datasets/machine_history.csv``).

    Returns:
        Path to the generated CSV dataset.
    """
    if num_records < len(MACHINE_IDS) * 12:
        raise ValueError("num_records must allow at least 12 chronological steps per machine.")

    rng = np.random.default_rng(seed)
    steps_per_machine = max(12, round(num_records / len(MACHINE_IDS)))
    lookahead_steps = DEFAULT_PREDICTION_WINDOW_MINUTES // STEP_MINUTES
    start_time = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)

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

    df = pd.DataFrame(all_rows, columns=list(MACHINE_HISTORY_COLUMNS))
    # Sort globally by timestamp ascending (and machine_id) so both global
    # chronological train/test splits and per-machine rolling windows are ordered.
    df = df.sort_values(by=["timestamp", "machine_id"], kind="mergesort").reset_index(
        drop=True
    )

    target_path = Path(output_path) if output_path is not None else DEFAULT_DATASET_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target_path, index=False)
    return target_path


if __name__ == "__main__":
    generated = generate_training_data()
    print(f"Generated machine training dataset at: {generated}")
