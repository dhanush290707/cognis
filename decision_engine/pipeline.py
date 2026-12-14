"""Decision Engine pipeline tying graph impact, interventions, and risk ranking.

Converts AI Engine predictions and a ``PlantSnapshot`` into prioritized
``DisruptionAlert`` objects with quantified INR ``BusinessImpact`` and ranked
what-if ``Intervention`` candidates.

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from decision_engine.config import DEFAULT_DECISION_CONFIG, DecisionEngineConfig
from decision_engine.dependency_graph import build_dependency_graph
from decision_engine.impact import calculate_business_impact
from decision_engine.risk import prioritize_alerts
from decision_engine.what_if import select_best_intervention, simulate_interventions
from shared.enums import AlertStatus
from shared.schemas import (
    DisruptionAlert,
    Intervention,
    PlantSnapshot,
    PredictionResult,
)


def _validate_inputs(
    predictions: Sequence[PredictionResult],
    snapshot: PlantSnapshot,
) -> None:
    if not isinstance(snapshot, PlantSnapshot):
        raise TypeError(
            f"Expected PlantSnapshot instance, got {type(snapshot).__name__}."
        )
    if predictions is None or isinstance(predictions, (str, bytes)):
        raise TypeError(
            f"Expected sequence of PredictionResult, got {type(predictions).__name__}."
        )
    for idx, pred in enumerate(predictions):
        if not isinstance(pred, PredictionResult):
            raise TypeError(
                f"predictions[{idx}] must be PredictionResult, got {type(pred).__name__}."
            )


def select_alert_recommended_intervention(alert: DisruptionAlert) -> Intervention | None:
    """Return the top-ranked feasible intervention for an alert, or None."""
    return select_best_intervention(alert.interventions)


def summarize_alert_decisions(alerts: Sequence[DisruptionAlert]) -> list[dict[str, Any]]:
    """Build a backend-friendly decision summary for prioritized alerts."""
    summaries: list[dict[str, Any]] = []
    for alert in alerts:
        selected = select_alert_recommended_intervention(alert)
        summaries.append(
            {
                "alert_id": alert.alert_id,
                "entity_id": alert.prediction.entity_id,
                "disruption_type": alert.prediction.disruption_type.value,
                "risk_level": alert.prediction.risk_level.value,
                "business_impact": alert.business_impact.model_dump(),
                "interventions": [item.model_dump() for item in alert.interventions],
                "selected_intervention": selected.model_dump() if selected is not None else None,
                "requires_human_review": selected is None,
            }
        )
    return summaries


def evaluate_disruptions(
    predictions: Sequence[PredictionResult],
    snapshot: PlantSnapshot,
    *,
    config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG,
    created_at: datetime | None = None,
) -> list[DisruptionAlert]:
    """Convert ML/operational predictions into prioritized DisruptionAlert objects.

    Does not mutate ``predictions`` or ``snapshot``, preserves ``probability=None``
    and raw anomaly scores, and propagates errors explicitly without fabricating
    fallback results.

    Args:
        predictions: Output predictions from AI Engine.
        snapshot: Current plant operational snapshot.
        config: Optional DecisionEngineConfig overriding prototype assumptions.
        created_at: Optional alert creation timestamp (defaults to current UTC).

    Returns:
        Prioritized list of DisruptionAlert objects (with ``recommendation=None``).
    """
    _validate_inputs(predictions, snapshot)
    if not predictions:
        return []

    alert_timestamp = created_at if created_at is not None else datetime.now(timezone.utc)
    shared_graph = build_dependency_graph(snapshot, config=config)
    use_default_cfg = config == DEFAULT_DECISION_CONFIG
    alerts: list[DisruptionAlert] = []

    for idx, pred in enumerate(predictions, start=1):
        pred_copy = pred.model_copy(deep=True)

        if use_default_cfg:
            impact = calculate_business_impact(pred_copy, snapshot, graph=shared_graph)
            interventions = simulate_interventions(
                pred_copy, impact, snapshot, graph=shared_graph
            )
        else:
            impact = calculate_business_impact(
                pred_copy, snapshot, config=config, graph=shared_graph
            )
            interventions = simulate_interventions(
                pred_copy, impact, snapshot, config=config, graph=shared_graph
            )

        alerts.append(
            DisruptionAlert(
                alert_id=f"ALT-{pred_copy.entity_id}-{idx:03d}",
                prediction=pred_copy,
                business_impact=impact,
                interventions=interventions,
                recommendation=None,
                status=AlertStatus.OPEN,
                created_at=alert_timestamp,
            )
        )

    return prioritize_alerts(alerts)
