"""Generative AI recommendation API route (POST /api/recommend).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter, HTTPException, status

from backend.config import get_settings
from backend.services.orchestrator import MOCK_DATA_SOURCE_LABEL, build_mock_alerts
from shared.enums import RiskLevel
from shared.schemas import AIRecommendation, RecommendRequest, RecommendResponse

router = APIRouter(tags=["Recommendations"])


@router.post("/recommend", response_model=RecommendResponse)
def generate_alert_recommendation(payload: RecommendRequest) -> RecommendResponse:
    """Generate or fetch an AI operational recommendation for an alert."""
    settings = get_settings()
    if settings.use_mock_data:
        alerts = build_mock_alerts()
        matched = next((a for a in alerts if a.alert_id == payload.alert_id), None)
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mock alert '{payload.alert_id}' not found.",
            )
        recommendation = matched.recommendation or AIRecommendation(
            summary=f"[MOCK SCAFFOLD] Prioritized response guidance for {matched.prediction.entity_id}.",
            likely_root_causes=matched.prediction.contributing_factors,
            recommended_intervention_id=(
                matched.interventions[0].intervention_id if matched.interventions else "INT-NONE"
            ),
            reasoning="Selected feasible intervention yields the highest net expected savings in INR.",
            urgency=RiskLevel(matched.prediction.risk_level),
            suggested_department="Plant Operations & Supply Chain",
        )
        return RecommendResponse(
            is_mock=True,
            data_source=MOCK_DATA_SOURCE_LABEL,
            alert_id=payload.alert_id,
            recommendation=recommendation,
        )

    # TODO (Member 4): Load alert context and invoke ai_engine.llm.generate_recommendation.
    raise NotImplementedError(
        "TODO (Member 4): Implement live recommendation generation in backend/routes/recommendations.py."
    )
