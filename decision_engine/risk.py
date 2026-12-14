"""Alert risk scoring and deterministic prioritization logic.

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

from shared.enums import RiskLevel
from shared.schemas import DisruptionAlert

RISK_SEVERITY_ORDER: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}


def compute_alert_priority_key(
    alert: DisruptionAlert,
) -> tuple[int, float, float, int, int, int, int, float]:
    """Build a deterministic, explainable sort key for a ``DisruptionAlert``.

    Ordering criteria (highest priority first):
    1. ``risk_level`` severity (``CRITICAL > HIGH > MEDIUM > LOW``).
    2. Effective financial exposure in INR: ``expected_financial_loss`` when
       available, falling back to ``estimated_financial_loss`` when ``None``.
    3. Worst-case ``estimated_financial_loss`` in INR.
    4. Time until disruption (``prediction_window_minutes`` ascending — sooner
       disruptions prioritize ahead of later ones).
    5. Number of affected customer orders (descending).
    6. Number of affected production lines (descending).
    7. Actionability: alerts with at least one feasible intervention rank ahead
       of ties with no feasible automated action, ordered by highest feasible
       net savings.

    Python's Timsort preserves the original input order stably when all priority
    components are equal.
    """
    impact = alert.business_impact
    expected_loss = impact.expected_financial_loss
    estimated_loss = float(impact.estimated_financial_loss)
    effective_exposure = (
        float(expected_loss) if expected_loss is not None else estimated_loss
    )
    window_minutes = max(0, int(alert.prediction.prediction_window_minutes))

    feasible_interventions = [item for item in alert.interventions if item.feasible]
    has_feasible = 0 if feasible_interventions else 1
    best_feasible_savings = max(
        (float(item.estimated_savings) for item in feasible_interventions),
        default=0.0,
    )

    return (
        -RISK_SEVERITY_ORDER[alert.prediction.risk_level],
        -round(effective_exposure, 2),
        -round(estimated_loss, 2),
        window_minutes,
        -len(impact.affected_customer_orders),
        -len(impact.affected_production_lines),
        has_feasible,
        -round(best_feasible_savings, 2),
    )


def prioritize_alerts(alerts: list[DisruptionAlert]) -> list[DisruptionAlert]:
    """Rank disruption alerts by severity, financial exposure, and operational scope.

    Does not mutate the input list or any ``DisruptionAlert`` objects, and
    preserves original input order stably when priority keys are equal.

    Args:
        alerts: Unsorted list of DisruptionAlert items.

    Returns:
        New list of DisruptionAlert items ordered highest priority first.
    """
    if not alerts:
        return []
    return sorted(alerts, key=compute_alert_priority_key)
