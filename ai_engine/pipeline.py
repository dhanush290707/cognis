"""Unified AI/ML and deterministic operational disruption prediction pipeline.

Combines:
1. Random Forest 60-minute machine failure probability estimates.
2. Isolation Forest raw anomaly decision scores (consolidated per machine without
   duplicating alerts).
3. Deterministic material shortage, workforce shortage, and quality deviation
   risk detections.

Prefers explicit dependency injection for ``historical_readings`` and
``historical_quality`` so the AI engine remains independently testable without
coupling to Member 2's live simulator or repository.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from ai_engine.anomaly import detect_anomalies
from ai_engine.model_loader import load_models
from ai_engine.operational_risks import detect_operational_risks
from ai_engine.predict import (
    _coerce_history_df,
    predict_disruptions as predict_machine_failures,
)
from ai_engine.risk_config import (
    DEFAULT_RISK_POLICY,
    RISK_SEVERITY_ORDER,
    RiskPolicyConfig,
    max_risk_level,
)
from shared.enums import RiskLevel
from shared.schemas import (
    MachineReading,
    PlantSnapshot,
    PredictionResult,
    QualityReading,
)

PipelineStatus = Literal["no_disruption_detected", "disruptions_detected"]
HistoryStatus = Literal["provided", "missing", "insufficient_history"]


@dataclass(frozen=True)
class PipelineExecutionResult:
    """Structured pipeline output distinguishing normal, missing-history, and risk states."""

    status: PipelineStatus
    history_status: HistoryStatus
    predictions: list[PredictionResult]
    machine_predictions: list[PredictionResult]
    machine_anomalies: list[PredictionResult]
    operational_risks: list[PredictionResult]
    warnings: list[str]


def _validate_snapshot(snapshot: PlantSnapshot) -> None:
    if not isinstance(snapshot, PlantSnapshot):
        raise TypeError(
            f"Expected PlantSnapshot instance, got {type(snapshot).__name__}."
        )


def _deduplicate_preserve_order(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _consolidate_machine_predictions(
    rf_results: Sequence[PredictionResult],
    if_results: Sequence[PredictionResult],
    activation_threshold: float,
    *,
    include_all_machines: bool = False,
) -> list[PredictionResult]:
    """Merge RF failure predictions and IF anomaly results into one record per machine."""
    rf_by_id = {pred.entity_id: pred for pred in rf_results}
    if_by_id = {anom.entity_id: anom for anom in if_results}

    ordered_machine_ids = list(dict.fromkeys([*rf_by_id.keys(), *if_by_id.keys()]))
    consolidated: list[PredictionResult] = []

    for mid in ordered_machine_ids:
        rf_pred = rf_by_id.get(mid)
        if_pred = if_by_id.get(mid)

        rf_prob = rf_pred.probability if rf_pred is not None else None
        if_score = if_pred.anomaly_score if if_pred is not None else None

        rf_triggered = rf_prob is not None and rf_prob >= activation_threshold
        if_triggered = (
            if_score is not None and if_score < 0.0
        ) or (if_pred is not None and if_pred.risk_level != RiskLevel.LOW)

        if not (rf_triggered or if_triggered or include_all_machines):
            continue

        base = rf_pred or if_pred
        assert base is not None

        rf_risk = rf_pred.risk_level if rf_pred is not None else RiskLevel.LOW
        if_risk = if_pred.risk_level if if_pred is not None else RiskLevel.LOW
        merged_risk = max_risk_level(rf_risk, if_risk)

        combined_factors = _deduplicate_preserve_order(
            [
                *(rf_pred.contributing_factors if rf_pred is not None else ()),
                *(if_pred.contributing_factors if if_pred is not None else ()),
            ]
        )

        consolidated.append(
            PredictionResult(
                entity_id=mid,
                disruption_type=base.disruption_type,
                probability=rf_prob,
                anomaly_score=if_score,
                prediction_window_minutes=base.prediction_window_minutes,
                risk_level=merged_risk,
                contributing_factors=combined_factors,
                timestamp=base.timestamp,
            )
        )

    return consolidated


def _resolve_history_status(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None,
    rf_results: Sequence[PredictionResult],
    repository: Any | None = None,
) -> tuple[Sequence[MachineReading] | pd.DataFrame | None, HistoryStatus, list[str]]:
    warnings: list[str] = []
    resolved_history = historical_readings

    # Integration hook for Member 2's OperationalRepository once implemented.
    if resolved_history is None and repository is not None:
        fetch_fn = getattr(repository, "get_machine_history", None)
        if callable(fetch_fn):
            try:
                resolved_history = fetch_fn()
            except NotImplementedError:
                warnings.append(
                    "OperationalRepository historical query is not yet implemented; "
                    "running single-snapshot inference without trailing history."
                )

    hist_df = _coerce_history_df(resolved_history)
    if hist_df is None or hist_df.empty:
        warnings.append(
            "No historical machine readings provided; rolling 15m/30m trends defaulted to single-reading values."
        )
        return None, "missing", warnings

    # Check if at least 2 trailing readings exist for machines in snapshot
    snapshot_machine_ids = {m.machine_id for m in snapshot.machine_readings}
    matching_hist = hist_df[hist_df["machine_id"].isin(snapshot_machine_ids)]
    if matching_hist.empty or len(matching_hist) < len(snapshot_machine_ids):
        warnings.append(
            "Provided historical readings cover fewer than 2 samples per machine; "
            "rolling volatility/trends may be incomplete."
        )
        return resolved_history, "insufficient_history", warnings

    # Also detect if any RF explanation noted insufficient history
    if any(
        "Insufficient historical readings" in factor
        for pred in rf_results
        for factor in pred.contributing_factors
    ):
        return resolved_history, "insufficient_history", warnings

    return resolved_history, "provided", warnings


def run_pipeline_with_diagnostics(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
    *,
    historical_quality: Sequence[QualityReading] | None = None,
    repository: Any | None = None,
    models_dir: str | Path | None = None,
    risk_policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_all_machines: bool = False,
) -> PipelineExecutionResult:
    """Execute the full Phase 2 inference pipeline and return status diagnostics.

    Raises:
        ModelLoadError: If trained Joblib/metadata artifacts are missing or incompatible.
        TypeError / ValueError: If ``snapshot`` or telemetry inputs are invalid.
    """
    _validate_snapshot(snapshot)

    # Load and validate model artifacts upfront so failures surface immediately
    bundle = load_models(models_dir=models_dir)

    effective_history, history_status, warnings = _resolve_history_status(
        snapshot=snapshot,
        historical_readings=historical_readings,
        rf_results=(),
        repository=repository,
    )

    rf_results = predict_machine_failures(
        snapshot=snapshot,
        historical_readings=effective_history,
        models_dir=models_dir,
        risk_policy=risk_policy,
    )
    if_results = detect_anomalies(
        snapshot=snapshot,
        historical_readings=effective_history,
        models_dir=models_dir,
        risk_policy=risk_policy,
    )

    # Re-check insufficient history based on actual computed 30m window counts
    if history_status == "provided" and any(
        "Insufficient historical readings" in factor
        for pred in rf_results
        for factor in pred.contributing_factors
    ):
        history_status = "insufficient_history"
        warnings.append(
            "One or more machines had < 2 readings in their trailing 30-minute window."
        )

    consolidated_machines = _consolidate_machine_predictions(
        rf_results=rf_results,
        if_results=if_results,
        activation_threshold=bundle.selected_threshold,
        include_all_machines=include_all_machines,
    )

    op_risks = detect_operational_risks(
        snapshot=snapshot,
        historical_quality=historical_quality,
        policy=risk_policy,
        include_low_risk=False,
    )

    all_predictions = [*consolidated_machines, *op_risks]
    all_predictions.sort(
        key=lambda p: (
            -RISK_SEVERITY_ORDER[p.risk_level],
            -(p.probability if p.probability is not None else -1.0),
            p.entity_id,
        )
    )

    has_disruption = any(p.risk_level != RiskLevel.LOW for p in all_predictions)
    status: PipelineStatus = (
        "disruptions_detected" if has_disruption else "no_disruption_detected"
    )

    return PipelineExecutionResult(
        status=status,
        history_status=history_status,
        predictions=all_predictions,
        machine_predictions=rf_results,
        machine_anomalies=if_results,
        operational_risks=op_risks,
        warnings=warnings,
    )


def predict_disruptions(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
    *,
    historical_quality: Sequence[QualityReading] | None = None,
    repository: Any | None = None,
    models_dir: str | Path | None = None,
    risk_policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_all_machines: bool = False,
) -> list[PredictionResult]:
    """Unified prediction entrypoint returning consolidated disruption predictions.

    Preserves the single-argument ``predict_disruptions(snapshot)`` contract while
    supporting optional ``historical_readings`` injection and operational risks.
    """
    result = run_pipeline_with_diagnostics(
        snapshot=snapshot,
        historical_readings=historical_readings,
        historical_quality=historical_quality,
        repository=repository,
        models_dir=models_dir,
        risk_policy=risk_policy,
        include_all_machines=include_all_machines,
    )
    return result.predictions


def run_ai_pipeline(
    snapshot: PlantSnapshot,
    historical_readings: Sequence[MachineReading] | pd.DataFrame | None = None,
    *,
    historical_quality: Sequence[QualityReading] | None = None,
    models_dir: str | Path | None = None,
) -> list[PredictionResult]:
    """Backward-compatible alias delegating to ``pipeline.predict_disruptions``."""
    return predict_disruptions(
        snapshot=snapshot,
        historical_readings=historical_readings,
        historical_quality=historical_quality,
        models_dir=models_dir,
    )
