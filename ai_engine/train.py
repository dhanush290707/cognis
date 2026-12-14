"""CPU-compatible ML model training, evaluation, and persistence for Cognis.

Trains:
1. ``RandomForestClassifier`` for binary 60-minute disruption prediction.
2. ``IsolationForest`` on normal operating telemetry for unsupervised anomaly scoring.

Important Methodological Notes:
- Uses strict chronological train / validation / test splits (~70% / 15% / 15%)
  with 60-minute purge gaps at split boundaries to prevent future target overlap.
- Classification threshold is selected exclusively on the validation partition.
- ``predict_proba`` outputs are estimated model probabilities on synthetic data,
  not validated real-world probabilities.
- ``IsolationForest`` outputs raw anomaly decision scores (higher = more normal,
  lower/negative = more anomalous) and must never be represented as probabilities.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from ai_engine.features import (
    FEATURE_COLUMNS,
    engineer_features,
    extract_feature_matrix,
)
from shared.constants import DEFAULT_PREDICTION_WINDOW_MINUTES, ML_TARGET_COLUMN

AI_ENGINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = AI_ENGINE_DIR.parent
DEFAULT_DATASET_PATH = PROJECT_ROOT / "data_engine" / "datasets" / "machine_history.csv"
DEFAULT_MODELS_DIR = AI_ENGINE_DIR / "models"

FAILURE_PREDICTOR_FILENAME = "failure_predictor.joblib"
ANOMALY_DETECTOR_FILENAME = "anomaly_detector.joblib"
METADATA_FILENAME = "metadata.json"

PURGE_GAP_MINUTES = DEFAULT_PREDICTION_WINDOW_MINUTES

RF_CONFIG: dict[str, Any] = {
    "n_estimators": 100,
    "max_depth": 12,
    "min_samples_leaf": 3,
    "class_weight": "balanced",
    "random_state": 42,
    "n_jobs": -1,
}

IF_CONFIG: dict[str, Any] = {
    "n_estimators": 100,
    "contamination": 0.05,
    "random_state": 42,
    "n_jobs": -1,
}


@dataclass(frozen=True)
class ChronologicalSplit:
    """Chronological train/validation/test DataFrames with 60-minute purge gaps."""

    train_df: pd.DataFrame
    val_df: pd.DataFrame
    test_df: pd.DataFrame
    purged_rows: int
    adjustment_note: str | None


def _has_sufficient_classes(
    df: pd.DataFrame,
    min_positives: int,
    min_negatives: int,
) -> bool:
    if df.empty:
        return False
    pos = int((df[ML_TARGET_COLUMN] == 1).sum())
    neg = int((df[ML_TARGET_COLUMN] == 0).sum())
    return pos >= min_positives and neg >= min_negatives


def split_chronologically_with_purge(
    df: pd.DataFrame,
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    purge_minutes: int = PURGE_GAP_MINUTES,
    min_positives_per_split: int = 5,
    min_negatives_per_split: int = 10,
) -> ChronologicalSplit:
    """Split an enriched DataFrame chronologically into train/val/test with purge gaps.

    Partitioning is performed over unique sorted timestamps so simultaneous readings
    across different machines stay in the same time partition. A trailing purge gap
    of ``purge_minutes`` (default 60 min) is excluded after ``train`` and after
    ``val`` so forward-looking ``failure_within_60min`` labels cannot overlap the
    subsequent evaluation partition.
    """
    if ML_TARGET_COLUMN not in df.columns:
        raise ValueError(f"Dataset is missing target column '{ML_TARGET_COLUMN}'.")

    sorted_df = df.sort_values(
        by=["timestamp", "machine_id"], kind="mergesort"
    ).reset_index(drop=True)

    unique_ts = pd.Index(sorted_df["timestamp"].unique()).sort_values()
    n_ts = len(unique_ts)
    if n_ts < 10:
        raise ValueError(
            f"At least 10 unique timestamps are required for chronological splitting (got {n_ts})."
        )

    total_pos = int((sorted_df[ML_TARGET_COLUMN] == 1).sum())
    total_neg = int((sorted_df[ML_TARGET_COLUMN] == 0).sum())
    effective_min_pos = min(min_positives_per_split, max(1, total_pos // 6))
    effective_min_neg = min(min_negatives_per_split, max(1, total_neg // 6))

    purge_delta = timedelta(minutes=purge_minutes)

    def _build_split(train_end_idx: int, val_share_of_remainder: float) -> ChronologicalSplit | None:
        if train_end_idx < 1 or train_end_idx >= n_ts - 2:
            return None
        train_end_ts = unique_ts[train_end_idx]
        val_candidates = unique_ts[unique_ts > train_end_ts + purge_delta]
        if len(val_candidates) < 3:
            return None

        val_end_idx = max(
            0,
            min(
                len(val_candidates) - 2,
                round(len(val_candidates) * val_share_of_remainder) - 1,
            ),
        )
        val_start_ts = val_candidates[0]
        val_end_ts = val_candidates[val_end_idx]

        test_candidates = unique_ts[unique_ts > val_end_ts + purge_delta]
        if len(test_candidates) < 1:
            return None
        test_start_ts = test_candidates[0]

        train_part = sorted_df[sorted_df["timestamp"] <= train_end_ts].copy()
        val_part = sorted_df[
            (sorted_df["timestamp"] >= val_start_ts) & (sorted_df["timestamp"] <= val_end_ts)
        ].copy()
        test_part = sorted_df[sorted_df["timestamp"] >= test_start_ts].copy()
        purged = len(sorted_df) - len(train_part) - len(val_part) - len(test_part)
        return ChronologicalSplit(
            train_df=train_part,
            val_df=val_part,
            test_df=test_part,
            purged_rows=purged,
            adjustment_note=None,
        )

    nominal_train_end_idx = max(1, int(round(train_ratio * n_ts)) - 1)
    nominal_val_share = val_ratio / max(1e-6, (1.0 - train_ratio))

    nominal_split = _build_split(nominal_train_end_idx, nominal_val_share)
    if nominal_split is not None and (
        _has_sufficient_classes(nominal_split.train_df, effective_min_pos, effective_min_neg)
        and _has_sufficient_classes(nominal_split.val_df, effective_min_pos, effective_min_neg)
        and _has_sufficient_classes(nominal_split.test_df, effective_min_pos, effective_min_neg)
    ):
        note = None
        if effective_min_pos < min_positives_per_split:
            note = (
                f"Low overall positive count ({total_pos}); minimum per-split "
                f"positive threshold relaxed to {effective_min_pos}."
            )
        return ChronologicalSplit(
            train_df=nominal_split.train_df,
            val_df=nominal_split.val_df,
            test_df=nominal_split.test_df,
            purged_rows=nominal_split.purged_rows,
            adjustment_note=note,
        )

    best_candidate: ChronologicalSplit | None = None
    best_distance = float("inf")
    for tr_frac in np.arange(0.55, 0.81, 0.02):
        cand_tr_idx = max(1, int(round(float(tr_frac) * n_ts)) - 1)
        for v_share in np.arange(0.35, 0.66, 0.05):
            cand = _build_split(cand_tr_idx, float(v_share))
            if cand is None:
                continue
            if (
                _has_sufficient_classes(cand.train_df, effective_min_pos, effective_min_neg)
                and _has_sufficient_classes(cand.val_df, effective_min_pos, effective_min_neg)
                and _has_sufficient_classes(cand.test_df, effective_min_pos, effective_min_neg)
            ):
                dist = abs(float(tr_frac) - train_ratio) + abs(float(v_share) - nominal_val_share)
                if dist < best_distance:
                    best_distance = dist
                    best_candidate = cand

    if best_candidate is not None:
        return ChronologicalSplit(
            train_df=best_candidate.train_df,
            val_df=best_candidate.val_df,
            test_df=best_candidate.test_df,
            purged_rows=best_candidate.purged_rows,
            adjustment_note=(
                "Nominal 70/15/15 chronological boundaries lacked sufficient positive/negative "
                "samples in at least one partition; boundaries were shifted chronologically "
                "while preserving 60-minute purge gaps."
            ),
        )

    if nominal_split is not None:
        return ChronologicalSplit(
            train_df=nominal_split.train_df,
            val_df=nominal_split.val_df,
            test_df=nominal_split.test_df,
            purged_rows=nominal_split.purged_rows,
            adjustment_note=(
                "Warning: dataset has insufficient class diversity across chronological "
                "partitions even after boundary search; proceeding with nominal split."
            ),
        )

    raise ValueError("Unable to construct valid chronological train/val/test partitions.")


def filter_normal_operating_records(train_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Select normal operating training records for Isolation Forest fitting.

    Excludes:
    1. Known failure precursor rows (``failure_within_60min == 1``).
    2. Identifiable breakdown/repair cooldown rows where sensors drop far below
       running baselines (``vibration_mm_s < 0.75`` or ``temperature_c < 58.0``).
    """
    is_non_precursor = train_df[ML_TARGET_COLUMN] == 0
    is_running_telemetry = (train_df["vibration_mm_s"] >= 0.75) & (
        train_df["temperature_c"] >= 58.0
    )
    normal_df = train_df[is_non_precursor & is_running_telemetry].copy()

    if normal_df.empty:
        normal_df = train_df[is_non_precursor].copy()

    stats = {
        "total_train_rows": int(len(train_df)),
        "excluded_precursor_rows": int((~is_non_precursor).sum()),
        "excluded_repair_or_offline_rows": int((is_non_precursor & ~is_running_telemetry).sum()),
        "normal_rows_retained": int(len(normal_df)),
    }
    return normal_df, stats


def select_classification_threshold(
    y_true: np.ndarray,
    y_prob: np.ndarray,
) -> tuple[float, dict[str, Any]]:
    """Select classification threshold on validation probabilities maximizing F1."""
    candidate_thresholds = np.round(np.arange(0.10, 0.91, 0.01), 2)
    best_threshold = 0.50
    best_f1 = -1.0
    best_recall = -1.0

    for thr in candidate_thresholds:
        preds = (y_prob >= thr).astype(int)
        f1 = float(f1_score(y_true, preds, zero_division=0))
        rec = float(recall_score(y_true, preds, zero_division=0))
        if (f1 > best_f1 + 1e-12) or (
            abs(f1 - best_f1) <= 1e-12
            and (rec > best_recall + 1e-12 or abs(thr - 0.50) < abs(best_threshold - 0.50))
        ):
            best_f1 = f1
            best_recall = rec
            best_threshold = float(thr)

    return best_threshold, {
        "selection_criterion": "max_f1_on_validation",
        "selected_threshold": best_threshold,
        "validation_f1_at_threshold": round(best_f1, 4),
    }


def compute_classification_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute binary classification metrics and confusion matrix at a fixed threshold."""
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    unique_classes = np.unique(y_true)
    has_both_classes = unique_classes.size == 2

    roc_auc = float(roc_auc_score(y_true, y_prob)) if has_both_classes else None
    pr_auc = float(average_precision_score(y_true, y_prob)) if has_both_classes else None

    return {
        "threshold": round(float(threshold), 4),
        "samples": int(len(y_true)),
        "positives": int((y_true == 1).sum()),
        "negatives": int((y_true == 0).sum()),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "confusion_matrix": {
            "matrix": [[tn, fp], [fn, tp]],
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
        },
    }


def _summarize_anomaly_scores(
    iso_model: IsolationForest,
    X: pd.DataFrame,
    y: np.ndarray,
) -> dict[str, Any]:
    """Summarize raw Isolation Forest decision scores (not failure probabilities)."""
    scores = iso_model.decision_function(X)
    flags = iso_model.predict(X)

    normal_mask = y == 0
    precursor_mask = y == 1
    return {
        "samples": int(len(X)),
        "flagged_anomaly_rate": round(float((flags == -1).mean()), 4),
        "raw_decision_score_mean": round(float(scores.mean()), 4),
        "raw_decision_score_p05": round(float(np.percentile(scores, 5)), 4),
        "raw_decision_score_min": round(float(scores.min()), 4),
        "raw_decision_score_max": round(float(scores.max()), 4),
        "normal_mean_score": (
            round(float(scores[normal_mask].mean()), 4) if normal_mask.any() else None
        ),
        "precursor_mean_score": (
            round(float(scores[precursor_mask].mean()), 4)
            if precursor_mask.any()
            else None
        ),
    }


def _infer_sampling_interval_minutes(df: pd.DataFrame) -> float:
    """Estimate sampling cadence in minutes from per-machine timestamp deltas."""
    deltas = (
        df.sort_values(by=["machine_id", "timestamp"])
        .groupby("machine_id")["timestamp"]
        .diff()
        .dropna()
        .dt.total_seconds()
        / 60.0
    )
    positive_deltas = deltas[deltas > 0]
    if positive_deltas.empty:
        return 5.0
    return round(float(positive_deltas.median()), 2)


def _class_dist(df: pd.DataFrame) -> dict[str, Any]:
    total = int(len(df))
    pos = int((df[ML_TARGET_COLUMN] == 1).sum())
    neg = total - pos
    return {
        "total": total,
        "positive": pos,
        "negative": neg,
        "positive_rate": round(pos / total, 6) if total > 0 else 0.0,
    }


def train_models(
    dataset_path: str | Path | None = None,
    *,
    models_dir: str | Path | None = None,
    rf_config: dict[str, Any] | None = None,
    if_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Train Random Forest and Isolation Forest models and persist artifacts.

    Args:
        dataset_path: Path to chronological machine telemetry CSV
            (defaults to ``data_engine/datasets/machine_history.csv``).
        models_dir: Destination directory for Joblib models and ``metadata.json``
            (defaults to ``ai_engine/models/``).
        rf_config: Optional override dictionary for ``RandomForestClassifier``.
        if_config: Optional override dictionary for ``IsolationForest``.

    Returns:
        Dictionary containing metadata, evaluation metrics, and artifact paths.
    """
    resolved_dataset = (
        Path(dataset_path).resolve() if dataset_path is not None else DEFAULT_DATASET_PATH
    )
    if not resolved_dataset.exists():
        raise FileNotFoundError(f"Training dataset not found: {resolved_dataset}")

    resolved_models_dir = (
        Path(models_dir).resolve() if models_dir is not None else DEFAULT_MODELS_DIR
    )
    resolved_models_dir.mkdir(parents=True, exist_ok=True)

    raw_df = pd.read_csv(resolved_dataset)
    if raw_df.empty:
        raise ValueError(f"Training dataset is empty: {resolved_dataset}")
    if ML_TARGET_COLUMN not in raw_df.columns:
        raise ValueError(
            f"Training dataset must contain target column '{ML_TARGET_COLUMN}'."
        )

    enriched_df = engineer_features(raw_df, preserve_row_order=False)
    enriched_df[ML_TARGET_COLUMN] = enriched_df[ML_TARGET_COLUMN].astype(int)

    split = split_chronologically_with_purge(enriched_df)

    X_train = extract_feature_matrix(split.train_df, already_engineered=True)
    y_train = split.train_df[ML_TARGET_COLUMN].to_numpy(dtype=int)

    X_val = extract_feature_matrix(split.val_df, already_engineered=True)
    y_val = split.val_df[ML_TARGET_COLUMN].to_numpy(dtype=int)

    X_test = extract_feature_matrix(split.test_df, already_engineered=True)
    y_test = split.test_df[ML_TARGET_COLUMN].to_numpy(dtype=int)

    effective_rf_config = {**RF_CONFIG, **(rf_config or {})}
    effective_if_config = {**IF_CONFIG, **(if_config or {})}

    rf_model = RandomForestClassifier(**effective_rf_config)
    rf_model.fit(X_train, y_train)

    val_probs = rf_model.predict_proba(X_val)[:, 1]
    selected_threshold, threshold_info = select_classification_threshold(y_val, val_probs)
    validation_metrics = compute_classification_metrics(y_val, val_probs, selected_threshold)

    test_probs = rf_model.predict_proba(X_test)[:, 1]
    test_metrics = compute_classification_metrics(y_test, test_probs, selected_threshold)

    normal_train_df, normal_filter_stats = filter_normal_operating_records(split.train_df)
    X_train_normal = extract_feature_matrix(normal_train_df, already_engineered=True)

    iso_model = IsolationForest(**effective_if_config)
    iso_model.fit(X_train_normal)

    val_anomaly_summary = _summarize_anomaly_scores(iso_model, X_val, y_val)
    test_anomaly_summary = _summarize_anomaly_scores(iso_model, X_test, y_test)

    rf_path = resolved_models_dir / FAILURE_PREDICTOR_FILENAME
    if_path = resolved_models_dir / ANOMALY_DETECTOR_FILENAME
    meta_path = resolved_models_dir / METADATA_FILENAME

    joblib.dump(rf_model, rf_path)
    joblib.dump(iso_model, if_path)

    sampling_interval_min = _infer_sampling_interval_minutes(enriched_df)
    metadata: dict[str, Any] = {
        "model_types": {
            "failure_predictor": type(rf_model).__name__,
            "anomaly_detector": type(iso_model).__name__,
        },
        "feature_names": list(FEATURE_COLUMNS),
        "feature_count": len(FEATURE_COLUMNS),
        "excluded_columns": ["machine_id", "production_line_id", "timestamp", ML_TARGET_COLUMN],
        "training_timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_path": str(resolved_dataset),
        "dataset_size": {
            "total_rows": int(len(enriched_df)),
            "machines": int(enriched_df["machine_id"].nunique()),
            "start_timestamp": enriched_df["timestamp"].min().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end_timestamp": enriched_df["timestamp"].max().strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "partition_sizes": {
            "train_rows": int(len(split.train_df)),
            "validation_rows": int(len(split.val_df)),
            "test_rows": int(len(split.test_df)),
            "purged_boundary_rows": int(split.purged_rows),
            "purge_gap_minutes": PURGE_GAP_MINUTES,
            "isolation_forest_normal_train": normal_filter_stats,
            "boundary_adjustment_note": split.adjustment_note,
        },
        "class_distribution": {
            "overall": _class_dist(enriched_df),
            "train": _class_dist(split.train_df),
            "validation": _class_dist(split.val_df),
            "test": _class_dist(split.test_df),
        },
        "prediction_horizon_minutes": DEFAULT_PREDICTION_WINDOW_MINUTES,
        "sampling_interval_minutes": sampling_interval_min,
        "selected_threshold": selected_threshold,
        "threshold_selection": threshold_info,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "isolation_forest_diagnostics": {
            "validation": val_anomaly_summary,
            "test": test_anomaly_summary,
        },
        "model_configuration": {
            "random_forest": effective_rf_config,
            "isolation_forest": effective_if_config,
            "feature_window_boundaries": {
                "15m": "(t - 15min, t] right-closed causal window",
                "30m": "(t - 30min, t] right-closed causal window",
                "trend_units": "units per minute (OLS linear slope)",
            },
        },
        "scikit_learn_version": sklearn.__version__,
        "artifacts": {
            "failure_predictor": str(rf_path),
            "anomaly_detector": str(if_path),
            "metadata": str(meta_path),
        },
        "limitations_and_notes": [
            "All metrics are evaluated on synthetic telemetry (machine_history.csv), not real plant logs.",
            "Random Forest predict_proba outputs are estimated model scores, not calibrated real-world failure probabilities.",
            "Isolation Forest decision_function outputs are raw anomaly scores, never failure probabilities.",
        ],
    }

    meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


def _print_summary(metadata: dict[str, Any]) -> None:
    ds = metadata["dataset_size"]
    parts = metadata["partition_sizes"]
    cd = metadata["class_distribution"]
    val = metadata["validation_metrics"]
    tst = metadata["test_metrics"]
    if_diag = metadata["isolation_forest_diagnostics"]

    print("=== Cognis AI Engine Phase 1 Training Summary ===")
    print(
        f"Dataset: {ds['total_rows']} rows across {ds['machines']} machines "
        f"({ds['start_timestamp']} -> {ds['end_timestamp']}), "
        f"cadence={metadata['sampling_interval_minutes']} min"
    )
    print(
        f"Partitions (purge={parts['purge_gap_minutes']}m, purged={parts['purged_boundary_rows']} rows): "
        f"train={parts['train_rows']}, val={parts['validation_rows']}, test={parts['test_rows']}"
    )
    if parts["boundary_adjustment_note"]:
        print(f"Split Note: {parts['boundary_adjustment_note']}")

    print(
        "Class Distribution (positive rate): "
        f"overall={cd['overall']['positive']}/{cd['overall']['total']} ({cd['overall']['positive_rate']:.2%}), "
        f"train={cd['train']['positive']}/{cd['train']['total']} ({cd['train']['positive_rate']:.2%}), "
        f"val={cd['validation']['positive']}/{cd['validation']['total']} ({cd['validation']['positive_rate']:.2%}), "
        f"test={cd['test']['positive']}/{cd['test']['total']} ({cd['test']['positive_rate']:.2%})"
    )
    print(f"Selected Validation Threshold: {metadata['selected_threshold']:.2f}")
    print(
        f"Validation Metrics: P={val['precision']:.4f}, R={val['recall']:.4f}, "
        f"F1={val['f1_score']:.4f}, BalAcc={val['balanced_accuracy']:.4f}, "
        f"ROC-AUC={val['roc_auc']}, PR-AUC={val['pr_auc']}, CM={val['confusion_matrix']['matrix']}"
    )
    print(
        f"Test Metrics:       P={tst['precision']:.4f}, R={tst['recall']:.4f}, "
        f"F1={tst['f1_score']:.4f}, BalAcc={tst['balanced_accuracy']:.4f}, "
        f"ROC-AUC={tst['roc_auc']}, PR-AUC={tst['pr_auc']}, CM={tst['confusion_matrix']['matrix']}"
    )
    if_norm = parts["isolation_forest_normal_train"]
    print(
        f"Isolation Forest Fit: {if_norm['normal_rows_retained']} normal rows "
        f"(excluded {if_norm['excluded_precursor_rows']} precursors, "
        f"{if_norm['excluded_repair_or_offline_rows']} repair/cooldown rows)"
    )
    print(
        f"IF Raw Decision Score (test): normal_mean={if_diag['test']['normal_mean_score']}, "
        f"precursor_mean={if_diag['test']['precursor_mean_score']}, "
        f"flagged_rate={if_diag['test']['flagged_anomaly_rate']:.2%}"
    )
    print("Saved Artifacts:")
    for name, path in metadata["artifacts"].items():
        print(f"  - {name}: {path}")
    print("Note: Metrics reflect synthetic dataset evaluation only; predict_proba is not real-world calibrated.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train Cognis Random Forest and Isolation Forest models."
    )
    parser.add_argument(
        "dataset_path",
        nargs="?",
        default=None,
        help="Optional path to chronological machine history CSV.",
    )
    parser.add_argument(
        "--dataset",
        dest="dataset_flag",
        default=None,
        help="Optional path to chronological machine history CSV (flag form).",
    )
    parser.add_argument(
        "--models-dir",
        dest="models_dir",
        default=None,
        help="Optional directory to write trained model artifacts.",
    )
    args = parser.parse_args(argv)
    resolved_dataset = args.dataset_flag or args.dataset_path
    metadata = train_models(dataset_path=resolved_dataset, models_dir=args.models_dir)
    _print_summary(metadata)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
