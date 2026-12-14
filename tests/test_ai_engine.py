"""Unit and integration tests for Phase 1 of Cognis AI/ML engine."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ai_engine.features import (
    BASE_NUMERIC_FEATURES,
    ENGINEERED_FEATURES,
    FEATURE_COLUMNS,
    engineer_features,
    extract_feature_matrix,
)
from ai_engine.train import (
    ANOMALY_DETECTOR_FILENAME,
    DEFAULT_DATASET_PATH,
    DEFAULT_MODELS_DIR,
    FAILURE_PREDICTOR_FILENAME,
    METADATA_FILENAME,
    filter_normal_operating_records,
    split_chronologically_with_purge,
    train_models,
)


def _make_sample_telemetry(
    machine_id: str,
    line_id: str,
    start: datetime,
    steps: int,
    *,
    base_temp: float = 70.0,
    temp_step: float = 0.0,
    base_vib: float = 2.0,
    vib_step: float = 0.0,
    base_cyc: float = 18.0,
    cyc_step: float = 0.0,
) -> pd.DataFrame:
    rows = []
    for i in range(steps):
        ts = start + timedelta(minutes=5 * i)
        rows.append(
            {
                "machine_id": machine_id,
                "production_line_id": line_id,
                "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "temperature_c": base_temp + i * temp_step,
                "vibration_mm_s": base_vib + i * vib_step,
                "operating_hours": 1000.0 + i * (5.0 / 60.0),
                "hours_since_maintenance": 50.0 + i * (5.0 / 60.0),
                "cycle_time_seconds": base_cyc + i * cyc_step,
            }
        )
    return pd.DataFrame(rows)


def test_feature_column_ordering_and_exclusions():
    """Verify exact feature ordering and exclusion of ID/timestamp/target columns."""
    expected = (
        "temperature_c",
        "vibration_mm_s",
        "operating_hours",
        "hours_since_maintenance",
        "cycle_time_seconds",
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
    assert FEATURE_COLUMNS == expected
    assert FEATURE_COLUMNS[:5] == BASE_NUMERIC_FEATURES
    assert FEATURE_COLUMNS[5:] == ENGINEERED_FEATURES

    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    df = _make_sample_telemetry("M-A1", "LINE-A", start, 8)
    df["failure_within_60min"] = 0

    X = extract_feature_matrix(df)
    assert tuple(X.columns) == FEATURE_COLUMNS
    for forbidden in ("machine_id", "production_line_id", "timestamp", "failure_within_60min"):
        assert forbidden not in X.columns


def test_missing_required_columns_raises():
    """Verify validation rejects DataFrames missing required sensor columns."""
    df = pd.DataFrame({"machine_id": ["M-A1"], "timestamp": ["2026-12-01T00:00:00Z"]})
    with pytest.raises(ValueError, match="missing required telemetry columns"):
        engineer_features(df)


def test_no_cross_machine_window_contamination():
    """Verify extreme readings on one machine never bleed into another machine's features."""
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    m1 = _make_sample_telemetry("M-A1", "LINE-A", start, 10, base_temp=999.0, base_vib=50.0)
    m2 = _make_sample_telemetry("M-A2", "LINE-A", start, 10, base_temp=70.0, base_vib=2.0)

    # Interleave and shuffle rows before engineering
    combined = pd.concat([m1, m2], ignore_index=True).sample(frac=1.0, random_state=7)
    enriched = engineer_features(combined)

    m2_rows = enriched[enriched["machine_id"] == "M-A2"]
    assert np.allclose(m2_rows["temperature_mean_15m"], 70.0)
    assert np.allclose(m2_rows["temperature_mean_30m"], 70.0)
    assert np.allclose(m2_rows["temperature_std_30m"], 0.0)
    assert np.allclose(m2_rows["temperature_trend_30m"], 0.0)
    assert np.allclose(m2_rows["vibration_mean_30m"], 2.0)


def test_no_future_data_leakage_and_linear_slope_units():
    """Verify altering future rows or future NaNs has zero effect on past features."""
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    # +2.0 C every 5 minutes => +0.4 C per minute slope
    df = _make_sample_telemetry(
        "M-B1",
        "LINE-B",
        start,
        12,
        base_temp=70.0,
        temp_step=2.0,
        base_vib=2.0,
        vib_step=0.5,
        base_cyc=20.0,
        cyc_step=0.25,
    )

    cutoff = 6  # first 6 steps (00:00 .. 00:25)
    baseline = engineer_features(df).iloc[:cutoff][list(FEATURE_COLUMNS)].reset_index(drop=True)

    # Corrupt future rows (>= cutoff) dramatically
    mutated = df.copy()
    mutated.loc[cutoff:, "temperature_c"] = 5000.0
    mutated.loc[cutoff:, "vibration_mm_s"] = 999.0
    mutated_feat = engineer_features(mutated).iloc[:cutoff][list(FEATURE_COLUMNS)].reset_index(drop=True)

    pd.testing.assert_frame_equal(baseline, mutated_feat)

    # Also verify exact linear slope in units/minute at step 5 (6 samples in 30m window)
    full = engineer_features(df)
    assert full.loc[5, "temperature_trend_30m"] == pytest.approx(0.4, abs=1e-6)
    assert full.loc[5, "vibration_trend_30m"] == pytest.approx(0.1, abs=1e-6)
    assert full.loc[5, "cycle_time_trend_30m"] == pytest.approx(0.05, abs=1e-6)


def test_insufficient_history_and_causal_missing_values():
    """Verify cold-start windows and missing telemetry are handled without NaNs or backfill."""
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    df = _make_sample_telemetry("M-C1", "LINE-C", start, 5, base_temp=68.0, temp_step=1.0)
    # Inject NaN at step 0 (cold start) and step 2 (should ffill from step 1, NOT bfill step 3)
    df.loc[0, "temperature_c"] = np.nan
    df.loc[2, "temperature_c"] = np.nan

    enriched = engineer_features(df)
    matrix = extract_feature_matrix(enriched, already_engineered=True)
    assert not matrix.isna().any().any()

    # Step 0 has insufficient history -> std=0, trend=0, means equal step 0 imputed temp
    assert enriched.loc[0, "temperature_std_30m"] == 0.0
    assert enriched.loc[0, "temperature_trend_30m"] == 0.0
    assert enriched.loc[0, "temperature_mean_15m"] == enriched.loc[0, "temperature_c"]
    # Step 2 forward-filled from step 1 (69.0), never back-filled from step 3 (71.0)
    assert enriched.loc[2, "temperature_c"] == pytest.approx(69.0)


def test_chronological_split_purge_gap_integrity():
    """Verify chronological splits enforce strict ordering and 60-minute purge gaps."""
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    frames = []
    for m_idx, mid in enumerate(("M-A1", "M-A2")):
        df_m = _make_sample_telemetry(mid, "LINE-A", start, 120)
        # Sprinkle positives across early, mid, and late intervals
        df_m["failure_within_60min"] = 0
        for pos_idx in (20, 21, 55, 56, 85, 86, 108, 109):
            df_m.loc[pos_idx + m_idx, "failure_within_60min"] = 1
        frames.append(df_m)

    enriched = engineer_features(pd.concat(frames, ignore_index=True))
    split = split_chronologically_with_purge(enriched, min_positives_per_split=2, min_negatives_per_split=5)

    assert split.purged_rows > 0
    assert split.train_df["timestamp"].max() + timedelta(minutes=60) < split.val_df["timestamp"].min()
    assert split.val_df["timestamp"].max() + timedelta(minutes=60) < split.test_df["timestamp"].min()


def test_lightweight_training_persistence_and_prediction(tmp_path, monkeypatch):
    """End-to-end lightweight test of training, artifact saving, loading, and inference."""
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    frames = []
    for mid in ("M-A1", "M-A2", "M-B1"):
        df_m = _make_sample_telemetry(mid, "LINE-A", start, 160, base_temp=70.0, base_vib=2.0)
        df_m["failure_within_60min"] = 0
        # Inject realistic degradation episodes in train, val, and test segments
        for episode_end in (35, 75, 125, 152):
            for offset in range(1, 10):
                idx = episode_end - offset
                df_m.loc[idx, "temperature_c"] = 88.0 - offset * 1.2
                df_m.loc[idx, "vibration_mm_s"] = 5.5 - offset * 0.25
                df_m.loc[idx, "failure_within_60min"] = 1
            # Inject an identifiable repair cooldown immediately after failure
            df_m.loc[episode_end, "temperature_c"] = 48.0
            df_m.loc[episode_end, "vibration_mm_s"] = 0.25
        frames.append(df_m)

    dataset_csv = tmp_path / "synthetic_small.csv"
    pd.concat(frames, ignore_index=True).to_csv(dataset_csv, index=False)
    models_out = tmp_path / "models"

    # Also test normal filter excludes precursors & repair cooldown rows
    enriched_sample = engineer_features(pd.read_csv(dataset_csv))
    normal_df, norm_stats = filter_normal_operating_records(enriched_sample)
    assert (normal_df["failure_within_60min"] == 0).all()
    assert norm_stats["excluded_precursor_rows"] > 0
    assert norm_stats["excluded_repair_or_offline_rows"] > 0

    # Change working directory to verify CWD independence
    monkeypatch.chdir(tmp_path)
    assert DEFAULT_DATASET_PATH.name == "machine_history.csv"
    assert DEFAULT_MODELS_DIR.name == "models"

    metadata = train_models(
        dataset_path=dataset_csv,
        models_dir=models_out,
        rf_config={"n_estimators": 10, "n_jobs": 1},
        if_config={"n_estimators": 10, "n_jobs": 1},
    )

    rf_path = models_out / FAILURE_PREDICTOR_FILENAME
    if_path = models_out / ANOMALY_DETECTOR_FILENAME
    meta_path = models_out / METADATA_FILENAME
    assert rf_path.exists()
    assert if_path.exists()
    assert meta_path.exists()

    loaded_meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert loaded_meta["feature_names"] == list(FEATURE_COLUMNS)
    assert 0.1 <= loaded_meta["selected_threshold"] <= 0.9
    assert "precision" in loaded_meta["validation_metrics"]
    assert "pr_auc" in loaded_meta["test_metrics"]
    assert "confusion_matrix" in loaded_meta["test_metrics"]

    rf_loaded = joblib.load(rf_path)
    if_loaded = joblib.load(if_path)
    assert rf_loaded.n_features_in_ == len(FEATURE_COLUMNS)
    assert if_loaded.n_features_in_ == len(FEATURE_COLUMNS)

    X_eval = extract_feature_matrix(enriched_sample.head(10), already_engineered=True)
    probs = rf_loaded.predict_proba(X_eval)[:, 1]
    assert probs.shape == (10,)
    assert np.all((probs >= 0.0) & (probs <= 1.0))

    raw_scores = if_loaded.decision_function(X_eval)
    flags = if_loaded.predict(X_eval)
    assert raw_scores.shape == (10,)
    assert set(flags).issubset({-1, 1})
    assert metadata["scikit_learn_version"]
