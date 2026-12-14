"""Lazy model artifact loader, validator, and in-memory cache for Cognis AI/ML engine.

Loads persisted Phase 1 artifacts from ``ai_engine/models/`` (relative to this
package directory, independent of current working directory):
- ``failure_predictor.joblib`` (RandomForestClassifier)
- ``anomaly_detector.joblib`` (IsolationForest)
- ``metadata.json`` (feature ordering, selected threshold, training metadata)

Never silently falls back to fabricated or random predictions when artifacts
are missing, unreadable, or incompatible.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
from sklearn.ensemble import IsolationForest, RandomForestClassifier

from ai_engine.features import FEATURE_COLUMNS

AI_ENGINE_DIR = Path(__file__).resolve().parent
DEFAULT_MODELS_DIR = AI_ENGINE_DIR / "models"

FAILURE_PREDICTOR_FILENAME = "failure_predictor.joblib"
ANOMALY_DETECTOR_FILENAME = "anomaly_detector.joblib"
METADATA_FILENAME = "metadata.json"

_REQUIRED_METADATA_KEYS: tuple[str, ...] = (
    "model_types",
    "feature_names",
    "selected_threshold",
    "prediction_horizon_minutes",
)


class ModelLoadError(RuntimeError):
    """Base error raised when trained AI model artifacts cannot be loaded safely."""


class ModelArtifactMissingError(ModelLoadError, FileNotFoundError):
    """Raised when one or more required model or metadata files do not exist."""


class ModelCompatibilityError(ModelLoadError, ValueError):
    """Raised when loaded models or metadata fail schema/feature compatibility checks."""


@dataclass(frozen=True)
class LoadedModelBundle:
    """Validated, cached bundle of trained Cognis ML models and metadata."""

    failure_predictor: RandomForestClassifier
    anomaly_detector: IsolationForest
    metadata: dict[str, Any]
    feature_names: tuple[str, ...]
    selected_threshold: float
    prediction_horizon_minutes: int
    models_dir: Path


_CACHE_LOCK = threading.Lock()
_MODEL_CACHE: dict[Path, LoadedModelBundle] = {}


def clear_model_cache() -> None:
    """Clear the in-memory model cache (primarily for tests or hot-reload)."""
    with _CACHE_LOCK:
        _MODEL_CACHE.clear()


def _validate_metadata(metadata: dict[str, Any], meta_path: Path) -> tuple[tuple[str, ...], float, int]:
    missing_keys = [key for key in _REQUIRED_METADATA_KEYS if key not in metadata]
    if missing_keys:
        raise ModelCompatibilityError(
            f"Model metadata at '{meta_path}' is missing required keys: {missing_keys}"
        )

    raw_features = metadata["feature_names"]
    if not isinstance(raw_features, list) or tuple(raw_features) != FEATURE_COLUMNS:
        raise ModelCompatibilityError(
            "Feature ordering mismatch between persisted metadata.json and ai_engine/features.py. "
            f"Expected {list(FEATURE_COLUMNS)}, got {raw_features}."
        )

    try:
        threshold = float(metadata["selected_threshold"])
    except (TypeError, ValueError) as exc:
        raise ModelCompatibilityError(
            f"Invalid selected_threshold in '{meta_path}': {metadata['selected_threshold']!r}"
        ) from exc
    if not (0.0 < threshold < 1.0):
        raise ModelCompatibilityError(
            f"selected_threshold in '{meta_path}' must be in (0.0, 1.0), got {threshold}."
        )

    try:
        horizon = int(metadata["prediction_horizon_minutes"])
    except (TypeError, ValueError) as exc:
        raise ModelCompatibilityError(
            f"Invalid prediction_horizon_minutes in '{meta_path}': "
            f"{metadata['prediction_horizon_minutes']!r}"
        ) from exc
    if horizon <= 0:
        raise ModelCompatibilityError(
            f"prediction_horizon_minutes must be positive, got {horizon}."
        )

    return tuple(raw_features), threshold, horizon


def _validate_estimator_compatibility(
    rf_model: Any,
    iso_model: Any,
    feature_names: tuple[str, ...],
) -> None:
    if not hasattr(rf_model, "predict_proba"):
        raise ModelCompatibilityError(
            f"Loaded failure predictor ({type(rf_model).__name__}) does not expose predict_proba()."
        )
    rf_n_features = getattr(rf_model, "n_features_in_", None)
    if rf_n_features != len(feature_names):
        raise ModelCompatibilityError(
            f"Failure predictor expects {rf_n_features} features, expected {len(feature_names)}."
        )
    rf_feature_names = getattr(rf_model, "feature_names_in_", None)
    if rf_feature_names is not None and tuple(rf_feature_names) != feature_names:
        raise ModelCompatibilityError(
            f"Failure predictor feature_names_in_ {list(rf_feature_names)} "
            f"does not match {list(feature_names)}."
        )

    if not hasattr(iso_model, "decision_function") or not hasattr(iso_model, "predict"):
        raise ModelCompatibilityError(
            f"Loaded anomaly detector ({type(iso_model).__name__}) lacks decision_function/predict."
        )
    iso_n_features = getattr(iso_model, "n_features_in_", None)
    if iso_n_features != len(feature_names):
        raise ModelCompatibilityError(
            f"Anomaly detector expects {iso_n_features} features, expected {len(feature_names)}."
        )
    iso_feature_names = getattr(iso_model, "feature_names_in_", None)
    if iso_feature_names is not None and tuple(iso_feature_names) != feature_names:
        raise ModelCompatibilityError(
            f"Anomaly detector feature_names_in_ {list(iso_feature_names)} "
            f"does not match {list(feature_names)}."
        )


def load_models(
    models_dir: str | Path | None = None,
    *,
    force_reload: bool = False,
) -> LoadedModelBundle:
    """Lazily load, validate, and cache trained ML models and metadata.

    Args:
        models_dir: Optional directory containing ``failure_predictor.joblib``,
            ``anomaly_detector.joblib``, and ``metadata.json``. Defaults to
            ``ai_engine/models/`` relative to this module.
        force_reload: If True, bypass cache and reload artifacts from disk.

    Returns:
        Validated ``LoadedModelBundle`` ready for CPU inference.

    Raises:
        ModelArtifactMissingError: If any required artifact file is missing.
        ModelCompatibilityError: If metadata or model estimators are incompatible.
    """
    resolved_dir = (
        Path(models_dir).resolve() if models_dir is not None else DEFAULT_MODELS_DIR.resolve()
    )

    with _CACHE_LOCK:
        if not force_reload and resolved_dir in _MODEL_CACHE:
            return _MODEL_CACHE[resolved_dir]

        rf_path = resolved_dir / FAILURE_PREDICTOR_FILENAME
        iso_path = resolved_dir / ANOMALY_DETECTOR_FILENAME
        meta_path = resolved_dir / METADATA_FILENAME

        missing_files = [str(p) for p in (rf_path, iso_path, meta_path) if not p.exists()]
        if missing_files:
            raise ModelArtifactMissingError(
                "Trained AI model artifacts are missing. Run 'python -m ai_engine.train' first. "
                f"Missing files: {missing_files}"
            )

        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ModelCompatibilityError(
                f"Failed to parse model metadata JSON at '{meta_path}': {exc}"
            ) from exc

        if not isinstance(metadata, dict):
            raise ModelCompatibilityError(
                f"Model metadata at '{meta_path}' must be a JSON object."
            )

        feature_names, threshold, horizon = _validate_metadata(metadata, meta_path)

        try:
            rf_model = joblib.load(rf_path)
            iso_model = joblib.load(iso_path)
        except Exception as exc:
            raise ModelCompatibilityError(
                f"Failed to deserialize Joblib model artifacts from '{resolved_dir}': {exc}"
            ) from exc

        _validate_estimator_compatibility(rf_model, iso_model, feature_names)

        bundle = LoadedModelBundle(
            failure_predictor=rf_model,
            anomaly_detector=iso_model,
            metadata=metadata,
            feature_names=feature_names,
            selected_threshold=threshold,
            prediction_horizon_minutes=horizon,
            models_dir=resolved_dir,
        )
        _MODEL_CACHE[resolved_dir] = bundle
        return bundle
