"""Unsupervised machine anomaly detection using trained Isolation Forest.

Preserves raw Isolation Forest ``decision_function`` scores (negative scores
indicate anomalous telemetry patterns relative to normal baseline operation)
and never represents anomaly scores as failure probabilities.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ai_engine.features import extract_feature_matrix
from ai_engine.model_loader import load_models
from ai_engine.predict import (
    build_machine_contributing_factors,
    prepare_machine_inference_features,
)
from ai_engine.risk_config import (
    DEFAULT_RISK_POLICY,
    RiskPolicyConfig,
    classify_anomaly_score,
)
from shared.enums import DisruptionType
from shared.schemas import MachineReading, PlantSnapshot, PredictionResult


def detect_anomalies(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
    *,
    models_dir: str | Path | None = None,
    risk_policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
) -> list[PredictionResult]:
    """Score machine telemetry patterns using the trained Isolation Forest.

    Args:
        snapshot: Current plant operational snapshot.
        historical_readings: Optional past machine telemetry readings for computing
            trailing 15m/30m windows and slopes.
        models_dir: Optional override directory containing trained artifacts.
        risk_policy: Configurable risk-level mapping policy.

    Returns:
        List of ``PredictionResult`` objects (one per machine) with
        ``probability=None`` and ``anomaly_score`` set to the raw Isolation Forest
        ``decision_function`` value.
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
    decision_scores = bundle.anomaly_detector.decision_function(X)
    pred_labels = bundle.anomaly_detector.predict(X)  # -1 = anomaly, 1 = normal

    results: list[PredictionResult] = []
    for idx, row in target_df.iterrows():
        machine_id = str(row["machine_id"])
        score = float(decision_scores[int(idx)])
        label = int(pred_labels[int(idx)])
        is_anomalous = score < 0.0 or label == -1
        risk_level = classify_anomaly_score(score, label, risk_policy)
        hist_count = history_counts.get(machine_id, 1)

        score_note = (
            f"Anomalous telemetry pattern detected (Isolation Forest raw decision score: "
            f"{score:.4f}; negative score indicates outlier, not failure probability)"
            if is_anomalous
            else f"Telemetry consistent with normal baseline (Isolation Forest raw decision score: {score:.4f})"
        )
        factors = build_machine_contributing_factors(
            row=row,
            history_count_30m=hist_count,
            extra_notes=[score_note],
        )

        results.append(
            PredictionResult(
                entity_id=machine_id,
                disruption_type=DisruptionType.MACHINE_FAILURE,
                probability=None,
                anomaly_score=round(score, 4),
                prediction_window_minutes=bundle.prediction_horizon_minutes,
                risk_level=risk_level,
                contributing_factors=factors,
                timestamp=pd.Timestamp(row["timestamp"]).to_pydatetime(),
            )
        )

    return results
