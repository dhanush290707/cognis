"""AI/ML Engine module for predictive maintenance, anomaly detection, and GenAI recommendations.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ai_engine.anomaly import detect_anomalies
    from ai_engine.features import FEATURE_COLUMNS, engineer_features
    from ai_engine.llm import (
        build_factual_intervention_comparison,
        build_recommendation_context,
        can_approve_intervention_id,
        clear_llm_caches,
        generate_recommendation,
        generate_recommendation_with_diagnostics,
    )
    from ai_engine.model_loader import clear_model_cache, load_models
    from ai_engine.operational_risks import detect_operational_risks
    from ai_engine.pipeline import run_ai_pipeline, run_pipeline_with_diagnostics
    from ai_engine.predict import predict_disruptions
    from ai_engine.train import train_models

__all__ = [
    "FEATURE_COLUMNS",
    "build_factual_intervention_comparison",
    "build_recommendation_context",
    "can_approve_intervention_id",
    "clear_llm_caches",
    "clear_model_cache",
    "detect_anomalies",
    "detect_operational_risks",
    "engineer_features",
    "generate_recommendation",
    "generate_recommendation_with_diagnostics",
    "load_models",
    "predict_disruptions",
    "run_ai_pipeline",
    "run_pipeline_with_diagnostics",
    "train_models",
]

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "FEATURE_COLUMNS": ("ai_engine.features", "FEATURE_COLUMNS"),
    "engineer_features": ("ai_engine.features", "engineer_features"),
    "clear_model_cache": ("ai_engine.model_loader", "clear_model_cache"),
    "load_models": ("ai_engine.model_loader", "load_models"),
    "detect_anomalies": ("ai_engine.anomaly", "detect_anomalies"),
    "detect_operational_risks": ("ai_engine.operational_risks", "detect_operational_risks"),
    "build_factual_intervention_comparison": (
        "ai_engine.llm",
        "build_factual_intervention_comparison",
    ),
    "build_recommendation_context": ("ai_engine.llm", "build_recommendation_context"),
    "can_approve_intervention_id": ("ai_engine.llm", "can_approve_intervention_id"),
    "clear_llm_caches": ("ai_engine.llm", "clear_llm_caches"),
    "generate_recommendation": ("ai_engine.llm", "generate_recommendation"),
    "generate_recommendation_with_diagnostics": (
        "ai_engine.llm",
        "generate_recommendation_with_diagnostics",
    ),
    "predict_disruptions": ("ai_engine.predict", "predict_disruptions"),
    "run_ai_pipeline": ("ai_engine.pipeline", "run_ai_pipeline"),
    "run_pipeline_with_diagnostics": ("ai_engine.pipeline", "run_pipeline_with_diagnostics"),
    "train_models": ("ai_engine.train", "train_models"),
}


def __getattr__(name: str) -> Any:
    """Lazily expose package symbols so ``python -m ai_engine.train`` avoids runpy warnings."""
    if name not in _EXPORT_MAP:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = _EXPORT_MAP[name]
    module = __import__(module_name, fromlist=[attr_name])
    return getattr(module, attr_name)
