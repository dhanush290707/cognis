"""Generative AI recommendation API route (POST /api/recommend).

Owned by: Member 4 — Backend.
"""

from fastapi import APIRouter, HTTPException, status

from backend.schemas import RecommendRequest, RecommendResponse
from backend.services.integration_service import integration_service

router = APIRouter(tags=["Recommendations"])


@router.post("/recommend", response_model=RecommendResponse)
def generate_alert_recommendation(payload: RecommendRequest) -> RecommendResponse:
    """Generate or fetch an AI operational recommendation for an alert."""
    result = integration_service.recommend_for_alert(payload.alert_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{payload.alert_id}' not found.",
        )
    recommendation, is_mock, data_source = result
    return RecommendResponse(
        is_mock=is_mock,
        data_source=data_source,
        alert_id=payload.alert_id,
        recommendation=recommendation,
    )
