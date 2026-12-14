"""Alert risk scoring and prioritization logic.

Owned by: Member 3 — Decision Engine.
"""

from shared.schemas import DisruptionAlert


def prioritize_alerts(alerts: list[DisruptionAlert]) -> list[DisruptionAlert]:
    """Rank disruption alerts by expected financial loss, urgency, and order deadlines.

    Args:
        alerts: Unsorted list of DisruptionAlert items.

    Returns:
        Prioritized list of DisruptionAlert items ordered highest priority first.

    Raises:
        NotImplementedError: Until Member 3 implements alert prioritization.
    """
    # TODO (Member 3): Sort alerts using expected_financial_loss (fallback to
    # estimated_financial_loss when probability is None), risk_level, and deadline proximity.
    raise NotImplementedError(
        "TODO (Member 3): Implement prioritize_alerts(alerts) in decision_engine/risk.py."
    )
