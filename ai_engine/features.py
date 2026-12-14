"""Shared feature engineering pipeline for Cognis AI/ML models.

Used by both offline training (``ai_engine/train.py``) and online inference.

Window Boundaries & Leakage Guarantees:
- Input rows are grouped strictly by ``machine_id`` and sorted ascending by UTC
  ``timestamp`` before computing any temporal feature. Rolling calculations never
  cross ``machine_id`` boundaries and never access observations with ``ts > t``.
- Trailing windows are right-closed intervals ``(t - W, t]``:
  - 15-minute trailing window: ``(t - 15 min, t]`` (3 samples at 5-minute cadence)
  - 30-minute trailing window: ``(t - 30 min, t]`` (6 samples at 5-minute cadence)
- Linear trend features (``*_trend_30m``) are ordinary least-squares slopes over
  points in ``(t - 30 min, t]``, expressed in **units per minute** (e.g., °C/min,
  mm/s/min, s/min).
- Missing sensor values are handled causally per machine via forward-fill only
  (never back-fill), with deterministic neutral fallback defaults when a machine's
  earliest reading is missing. Insufficient trailing history (``count < 2``)
  explicitly yields ``0.0`` for standard deviation and linear slope.
- Identifiers and target columns (``machine_id``, ``production_line_id``,
  ``timestamp``, ``failure_within_60min``) are never included in ``FEATURE_COLUMNS``.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from shared.constants import ML_TARGET_COLUMN
from shared.schemas import MachineReading

REQUIRED_INPUT_COLUMNS: tuple[str, ...] = (
    "machine_id",
    "production_line_id",
    "timestamp",
    "temperature_c",
    "vibration_mm_s",
    "operating_hours",
    "hours_since_maintenance",
    "cycle_time_seconds",
)

NON_FEATURE_COLUMNS: tuple[str, ...] = (
    "machine_id",
    "production_line_id",
    "timestamp",
    ML_TARGET_COLUMN,
)

BASE_NUMERIC_FEATURES: tuple[str, ...] = (
    "temperature_c",
    "vibration_mm_s",
    "operating_hours",
    "hours_since_maintenance",
    "cycle_time_seconds",
)

ENGINEERED_FEATURES: tuple[str, ...] = (
    "temperature_mean_15m",
    "temperature_mean_30m",
    "temperature_std_30m",
    "temperature_trend_30m",
    "vibration_mean_15m",
    "vibration_mean_30m",
    "vibration_std_30m",
    "vibration_trend_30m",
    "cycle_time_mean_30m",
    "cycle_time_trend_30m",
)

FEATURE_COLUMNS: tuple[str, ...] = BASE_NUMERIC_FEATURES + ENGINEERED_FEATURES

# Deterministic causal fallbacks used ONLY when a machine's initial telemetry row
# contains NaN (no prior machine observation available for forward-fill).
_CAUSAL_COLD_START_DEFAULTS: dict[str, float] = {
    "temperature_c": 70.0,
    "vibration_mm_s": 2.0,
    "operating_hours": 0.0,
    "hours_since_maintenance": 0.0,
    "cycle_time_seconds": 18.0,
}


def validate_input_columns(df: pd.DataFrame) -> None:
    """Validate that required telemetry columns exist in the input DataFrame."""
    missing = [col for col in REQUIRED_INPUT_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            f"Input DataFrame is missing required telemetry columns: {missing}"
        )


def machine_readings_to_dataframe(readings: Sequence[MachineReading]) -> pd.DataFrame:
    """Convert Pydantic ``MachineReading`` objects into a feature-ready DataFrame."""
    if not readings:
        return pd.DataFrame(columns=list(REQUIRED_INPUT_COLUMNS))

    rows = [
        {
            "machine_id": r.machine_id,
            "production_line_id": r.production_line_id,
            "timestamp": r.timestamp,
            "temperature_c": r.temperature_c,
            "vibration_mm_s": r.vibration_mm_s,
            "operating_hours": r.operating_hours,
            "hours_since_maintenance": r.hours_since_maintenance,
            "cycle_time_seconds": r.cycle_time_seconds,
        }
        for r in readings
    ]
    return pd.DataFrame(rows, columns=list(REQUIRED_INPUT_COLUMNS))


def _compute_ols_slope(times_min: np.ndarray, values: np.ndarray) -> float:
    """Compute lightweight OLS linear slope (units/minute) for a trailing window."""
    if times_min.size < 2:
        return 0.0
    x_mean = float(times_min.mean())
    dx = times_min - x_mean
    denom = float(np.dot(dx, dx))
    if denom <= 1e-12:
        return 0.0
    y_mean = float(values.mean())
    dy = values - y_mean
    return float(np.dot(dx, dy) / denom)


def _compute_machine_trailing_features(group: pd.DataFrame) -> pd.DataFrame:
    """Compute causal timestamp-aware trailing features for a single machine."""
    # Group is already sorted ascending by timestamp.
    # Compute elapsed minutes via dt.total_seconds() so resolution (s/ms/us/ns) in pandas 2/3 never skews units.
    t0 = group["timestamp"].iloc[0]
    ts_minutes = (group["timestamp"] - t0).dt.total_seconds().to_numpy(dtype=np.float64) / 60.0

    temp = group["temperature_c"].to_numpy(dtype=np.float64)
    vib = group["vibration_mm_s"].to_numpy(dtype=np.float64)
    cyc = group["cycle_time_seconds"].to_numpy(dtype=np.float64)

    n = len(group)
    temp_mean_15m = np.empty(n, dtype=np.float64)
    temp_mean_30m = np.empty(n, dtype=np.float64)
    temp_std_30m = np.empty(n, dtype=np.float64)
    temp_trend_30m = np.empty(n, dtype=np.float64)

    vib_mean_15m = np.empty(n, dtype=np.float64)
    vib_mean_30m = np.empty(n, dtype=np.float64)
    vib_std_30m = np.empty(n, dtype=np.float64)
    vib_trend_30m = np.empty(n, dtype=np.float64)

    cyc_mean_30m = np.empty(n, dtype=np.float64)
    cyc_trend_30m = np.empty(n, dtype=np.float64)

    # Right-closed trailing boundaries: (t - 15m, t] and (t - 30m, t].
    starts_15m = np.searchsorted(ts_minutes, ts_minutes - 15.0, side="right")
    starts_30m = np.searchsorted(ts_minutes, ts_minutes - 30.0, side="right")
    ends = np.searchsorted(ts_minutes, ts_minutes, side="right")

    for idx in range(n):
        s15 = int(starts_15m[idx])
        s30 = int(starts_30m[idx])
        end = int(ends[idx])

        # Safety fallback if duplicate/edge timestamps leave empty slice
        if s15 >= end:
            s15 = idx
            end = max(end, idx + 1)
        if s30 >= end:
            s30 = idx
            end = max(end, idx + 1)

        temp_mean_15m[idx] = float(temp[s15:end].mean())
        vib_mean_15m[idx] = float(vib[s15:end].mean())

        t_win = ts_minutes[s30:end]
        temp_win = temp[s30:end]
        vib_win = vib[s30:end]
        cyc_win = cyc[s30:end]

        temp_mean_30m[idx] = float(temp_win.mean())
        vib_mean_30m[idx] = float(vib_win.mean())
        cyc_mean_30m[idx] = float(cyc_win.mean())

        if temp_win.size >= 2:
            temp_std_30m[idx] = float(temp_win.std(ddof=1))
            vib_std_30m[idx] = float(vib_win.std(ddof=1))
        else:
            temp_std_30m[idx] = 0.0
            vib_std_30m[idx] = 0.0

        temp_trend_30m[idx] = _compute_ols_slope(t_win, temp_win)
        vib_trend_30m[idx] = _compute_ols_slope(t_win, vib_win)
        cyc_trend_30m[idx] = _compute_ols_slope(t_win, cyc_win)

    out = group.copy()
    out["temperature_mean_15m"] = temp_mean_15m
    out["temperature_mean_30m"] = temp_mean_30m
    out["temperature_std_30m"] = temp_std_30m
    out["temperature_trend_30m"] = temp_trend_30m
    out["vibration_mean_15m"] = vib_mean_15m
    out["vibration_mean_30m"] = vib_mean_30m
    out["vibration_std_30m"] = vib_std_30m
    out["vibration_trend_30m"] = vib_trend_30m
    out["cycle_time_mean_30m"] = cyc_mean_30m
    out["cycle_time_trend_30m"] = cyc_trend_30m
    return out


def engineer_features(
    df: pd.DataFrame,
    *,
    preserve_row_order: bool = False,
) -> pd.DataFrame:
    """Validate, parse timestamps, impute causally, and compute trailing features.

    Args:
        df: Raw telemetry DataFrame containing ``REQUIRED_INPUT_COLUMNS``.
        preserve_row_order: If False (default), returns rows sorted globally by
            ``(timestamp, machine_id)``. If True, restores the input DataFrame's
            original row ordering after per-machine chronological computation.

    Returns:
        Copy of ``df`` enriched with parsed UTC ``timestamp`` and all 15
        columns in ``FEATURE_COLUMNS``.
    """
    validate_input_columns(df)

    if df.empty:
        empty_out = df.copy()
        empty_out["timestamp"] = pd.to_datetime(empty_out["timestamp"], utc=True)
        for col in ENGINEERED_FEATURES:
            empty_out[col] = pd.Series(dtype="float64")
        return empty_out

    work = df.copy()
    work["_orig_pos"] = np.arange(len(work))
    work["timestamp"] = pd.to_datetime(work["timestamp"], utc=True, errors="raise")

    for col in BASE_NUMERIC_FEATURES:
        work[col] = pd.to_numeric(work[col], errors="raise").astype(np.float64)

    # Sort strictly by machine_id then timestamp ascending before causal imputation
    work = work.sort_values(
        by=["machine_id", "timestamp", "_orig_pos"], kind="mergesort"
    ).reset_index(drop=True)

    # Causal missing-value handling per machine: forward-fill only, then cold-start defaults
    for col in BASE_NUMERIC_FEATURES:
        work[col] = work.groupby("machine_id", sort=False)[col].ffill()
        work[col] = work[col].fillna(_CAUSAL_COLD_START_DEFAULTS[col])

    # Compute trailing window features strictly within each machine_id group
    machine_frames = [
        _compute_machine_trailing_features(group)
        for _, group in work.groupby("machine_id", sort=False)
    ]
    enriched = pd.concat(machine_frames, axis=0)

    if preserve_row_order:
        enriched = enriched.sort_values(by="_orig_pos", kind="mergesort")
    else:
        enriched = enriched.sort_values(
            by=["timestamp", "machine_id"], kind="mergesort"
        )

    enriched = enriched.drop(columns=["_orig_pos"]).reset_index(drop=True)
    return enriched


def extract_feature_matrix(
    df: pd.DataFrame,
    *,
    already_engineered: bool = False,
) -> pd.DataFrame:
    """Return the exact ordered numerical model input matrix ``X``.

    Excludes ``machine_id``, ``production_line_id``, ``timestamp``, and any
    target columns, guaranteeing consistent column ordering across training
    and inference.
    """
    enriched = (
        df
        if already_engineered and all(c in df.columns for c in FEATURE_COLUMNS)
        else engineer_features(df, preserve_row_order=True)
    )
    matrix = enriched.loc[:, list(FEATURE_COLUMNS)].astype(np.float64)
    if matrix.isna().any().any():
        raise ValueError("Engineered feature matrix contains NaN values.")
    return matrix
