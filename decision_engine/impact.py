"""Cascading operational and financial business impact calculator.

Owned by: Member 3 — Decision Engine.
"""

from shared.schemas import BusinessImpact, PlantSnapshot, PredictionResult


def calculate_business_impact(
    prediction: PredictionResult,
    snapshot: PlantSnapshot,
) -> BusinessImpact:
    """Compute downstream affected lines, customer orders, downtime, and loss in INR.

    Uses the NetworkX dependency graph to trace affected production lines and
    customer orders. Sets ``expected_financial_loss`` to ``None`` when
    ``prediction.probability`` is ``None``.

    Args:
        prediction: Disruption prediction result for an entity.
        snapshot: Current plant operational snapshot.

    Returns:
        BusinessImpact quantified in INR, hours, and units.

    Raises:
        NotImplementedError: Until Member 3 implements impact calculation.
    """
    # TODO (Member 3): Traverse build_dependency_graph(snapshot) from
    # prediction.entity_id, sum line downtime costs and order delay penalties in INR.
    raise NotImplementedError(
        "TODO (Member 3): Implement calculate_business_impact(prediction, snapshot) in decision_engine/impact.py."
    )
