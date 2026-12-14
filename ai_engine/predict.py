"""Machine failure probability prediction using trained Random Forest model.

Outputs estimated model probabilities from synthetic-trained artifacts using
``ai_engine/features.py`` and the validation-selected threshold in ``metadata.json``.
Treat ``probability`` as an uncalibrated synthetic-model estimate, not a
validated real-world probability.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ai_engine.features import (
    engineer_features,
    extract_feature_matrix,
    machine_readings_to_dataframe,
    validate_input_columns,
)
from ai_engine.model_loader import load_models
from ai_engine.risk_config import (
    DEFAULT_RISK_POLICY,
    RiskPolicyConfig,
    classify_failure_probability,
)
from shared.enums import DisruptionType
from shared.schemas import MachineReading, PlantSnapshot, PredictionResult


def _coerce_history_df(
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None,
) -> pd.DataFrame | None:
    if historical_readings is None:
        return None
    if isinstance(historical_readings, pd.DataFrame):
        if historical_readings.empty:
            return None
        validate_input_columns(historical_readings)
        hist_df = historical_readings.copy()
    else:
        if not historical_readings:
            return None
        hist_df = machine_readings_to_dataframe(historical_readings)

    hist_df["timestamp"] = pd.to_datetime(hist_df["timestamp"], utc=True, errors="raise")
    return hist_df


def prepare_machine_inference_features(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Combine current snapshot readings with strictly past historical telemetry.

    Reuses ``ai_engine/features.py`` without duplicating feature calculations.
    Ensures zero future leakage by discarding any historical rows strictly after
    each machine's latest snapshot timestamp.

    Returns:
        Tuple of:
        - Enriched DataFrame containing exactly one latest row per machine in
          ``snapshot.machine_readings`` with all 15 ``FEATURE_COLUMNS``.
        - Mapping ``machine_id -> trailing_30m_sample_count`` for insufficient-history checks.
    """
    current_df = machine_readings_to_dataframe(snapshot.machine_readings)
    if current_df.empty:
        return current_df, {}

    current_df["timestamp"] = pd.to_datetime(current_df["timestamp"], utc=True, errors="raise")
    current_df["_order"] = np.arange(len(current_df))
    current_df = (
        current_df.sort_values(by=["machine_id", "timestamp", "_order"], kind="mergesort")
        .drop_duplicates(subset=["machine_id"], keep="last")
        .sort_values(by="_order", kind="mergesort")
        .drop(columns=["_order"])
        .reset_index(drop=True)
    )
    machine_order = list(current_df["machine_id"])
    latest_ts_by_machine = dict(zip(current_df["machine_id"], current_df["timestamp"]))

    current_df["_is_target"] = True
    hist_df = _coerce_history_df(historical_readings)

    if hist_df is not None and not hist_df.empty:
        # Filter strictly to machines in snapshot and timestamps <= current reading (zero future leakage)
        hist_df = hist_df[hist_df["machine_id"].isin(machine_order)].copy()
        if not hist_df.empty:
            cutoff_series = hist_df["machine_id"].map(latest_ts_by_machine)
            hist_df = hist_df[hist_df["timestamp"] <= cutoff_series].copy()
        if not hist_df.empty:
            hist_df["_is_target"] = False
            combined = pd.concat([hist_df, current_df], ignore_index=True)
        else:
            combined = current_df.copy()
    else:
        combined = current_df.copy()

    # Keep current reading when (machine_id, timestamp) collides
    combined = (
        combined.sort_values(by=["machine_id", "timestamp", "_is_target"], kind="mergesort")
        .drop_duplicates(subset=["machine_id", "timestamp"], keep="last")
        .reset_index(drop=True)
    )

    enriched = engineer_features(combined, preserve_row_order=False)

    history_counts: dict[str, int] = {}
    target_rows: list[pd.Series] = []
    for mid in machine_order:
        m_df = enriched[enriched["machine_id"] == mid]
        target_ts = latest_ts_by_machine[mid]
        window_start = target_ts - pd.Timedelta(minutes=30)
        count_30m = int(
            ((m_df["timestamp"] > window_start) & (m_df["timestamp"] <= target_ts)).sum()
        )
        history_counts[mid] = count_30m

        matched = m_df[m_df["timestamp"] == target_ts]
        target_rows.append(matched.iloc[-1])

    target_df = pd.DataFrame(target_rows).reset_index(drop=True)
    return target_df, history_counts


def build_machine_contributing_factors(
    row: pd.Series,
    history_count_30m: int,
    *,
    extra_notes: Sequence[str] | None = None,
) -> list[str]:
    """Build instance-specific explanations strictly from observed telemetry and trends."""
    factors: list[str] = []

    temp = float(row["temperature_c"])
    temp_mean = float(row["temperature_mean_30m"])
    temp_trend = float(row["temperature_trend_30m"])

    vib = float(row["vibration_mm_s"])
    vib_mean = float(row["vibration_mean_30m"])
    vib_trend = float(row["vibration_trend_30m"])

    cyc = float(row["cycle_time_seconds"])
    cyc_mean = float(row["cycle_time_mean_30m"])
    cyc_trend = float(row["cycle_time_trend_30m"])

    hrs_maint = float(row["hours_since_maintenance"])

    if temp >= 82.0:
        factors.append(
            f"Elevated temperature at {temp:.1f}°C (trailing 30m mean {temp_mean:.1f}°C)"
        )
    elif temp < 58.0:
        factors.append(
            f"Low temperature reading ({temp:.1f}°C), consistent with offline/cooldown state"
        )

    if temp_trend >= 0.08:
        factors.append(
            f"Rising temperature trend (+{temp_trend:.2f}°C/min over trailing 30m)"
        )

    if vib >= 3.2:
        factors.append(
            f"Elevated RMS vibration at {vib:.2f} mm/s (trailing 30m mean {vib_mean:.2f} mm/s)"
        )
    elif vib < 0.75:
        factors.append(
            f"Low vibration reading ({vib:.2f} mm/s), consistent with stopped/repair state"
        )

    if vib_trend >= 0.03:
        factors.append(
            f"Rising vibration trend (+{vib_trend:.3f} mm/s per min over trailing 30m)"
        )

    if (cyc - cyc_mean) >= 1.2 or cyc >= 23.0:
        factors.append(
            f"Elevated cycle time at {cyc:.2f}s (trailing 30m mean {cyc_mean:.2f}s)"
        )
    if cyc_trend >= 0.03:
        factors.append(
            f"Slowing cycle-time trend (+{cyc_trend:.3f} s/min over trailing 30m)"
        )

    if hrs_maint >= 250.0:
        factors.append(f"Extended operating time since maintenance ({hrs_maint:.1f} h)")

    if history_count_30m < 2:
        factors.append(
            f"Insufficient historical readings ({history_count_30m} sample in trailing 30m); "
            "rolling volatility and slope defaulted to 0.0"
        )
    elif history_count_30m < 6:
        factors.append(
            f"Partial trailing history ({history_count_30m}/6 samples in trailing 30m)"
        )

    if extra_notes:
        factors.extend(extra_notes)

    if not factors or (
        len(factors) == 1 and factors[0].startswith(("Insufficient", "Partial"))
    ):
        factors.insert(
            0,
            f"Observed telemetry within nominal operating bounds "
            f"(temp {temp:.1f}°C, vibration {vib:.2f} mm/s, cycle {cyc:.1f}s)",
        )

    return factors


def predict_disruptions(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
    *,
    models_dir: str | Path | None = None,
    risk_policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
) -> list[PredictionResult]:
    """Predict 60-minute machine failure probabilities across all machines in a snapshot.

    Uses the trained ``RandomForestClassifier`` and validation-selected threshold
    from ``ai_engine/models/metadata.json``.

    Args:
        snapshot: Current plant operational snapshot.
        historical_readings: Optional past machine telemetry readings for computing
            trailing 15m/30m windows and slopes.
        models_dir: Optional override directory containing trained artifacts.
        risk_policy: Configurable risk-level mapping policy.

    Returns:
        List of ``PredictionResult`` objects, one per machine in ``snapshot``.
    """
    if not snapshot.machine_readings:
        return []

    bundle = load_models(models_dir=models_dir)
    target_df, history_counts = prepare_machine_inference_features(
        snapshot=snapshot,
        historical_readings=historical_readings,
    )
    if target_df.empty:
        return []

    X = extract_feature_matrix(target_df, already_engineered=True)
    probs = bundle.failure_predictor.predict_proba(X)[:, 1]
    threshold = bundle.selected_threshold

    results: list[PredictionResult] = []
    for idx, row in target_df.iterrows():
        machine_id = str(row["machine_id"])
        prob = float(np.clip(probs[int(idx)], 0.0, 1.0))
        risk_level = classify_failure_probability(prob, threshold, risk_policy)
        hist_count = history_counts.get(machine_id, 1)

        threshold_note = (
            f"RF failure score {prob:.3f} >= threshold {threshold:.2f} (synthetic-model estimate)"
            if prob >= threshold
            else f"RF failure score {prob:.3f} < threshold {threshold:.2f} (synthetic-model estimate)"
        )
        factors = build_machine_contributing_factors(
            row=row,
            history_count_30m=hist_count,
            extra_notes=[threshold_note],
        )

        results.append(
            PredictionResult(
                entity_id=machine_id,
                disruption_type=DisruptionType.MACHINE_FAILURE,
                probability=round(prob, 4),
                anomaly_score=None,
                prediction_window_minutes=bundle.prediction_horizon_minutes,
                risk_level=risk_level,
                contributing_factors=factors,
                timestamp=pd.Timestamp(row["timestamp"]).to_pydatetime(),
            )
        )

    return results
