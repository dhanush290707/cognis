"""Phase 4 regression tests: LLM grounding, consistency, fallback cache reliability, and smoke demo."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from openai import APITimeoutError

from ai_engine.llm import (
    DEPARTMENT_BY_DISRUPTION,
    HUMAN_REVIEW_INTERVENTION_ID,
    NvidiaLLMConfig,
    build_recommendation_context,
    can_approve_intervention_id,
    clear_llm_caches,
    generate_recommendation_with_diagnostics,
)
from ai_engine.model_loader import load_models
from ai_engine.smoke_demo import run_smoke_demo
from shared.enums import DisruptionType, RiskLevel
from tests.test_ai_engine_phase3 import _mock_openai_completion, _sample_inputs


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    clear_llm_caches()
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    monkeypatch.delenv("NVIDIA_MODEL", raising=False)
    yield
    clear_llm_caches()


def test_context_includes_authoritative_intervention_summary_and_ranking():
    """Verify Phase 4 context exposes counts, feasible/infeasible IDs, lowest-cost ID, and ranking."""
    prediction, impact, interventions = _sample_inputs()
    ctx = build_recommendation_context(prediction, impact, interventions)

    summary = ctx["intervention_summary"]
    assert summary["total_intervention_count"] == 3
    assert summary["feasible_intervention_count"] == 2
    assert summary["infeasible_intervention_count"] == 1
    assert summary["feasible_intervention_ids"] == ["INT-PM-SWAP", "INT-THROTTLE"]
    assert summary["infeasible_intervention_ids"] == ["INT-INFEASIBLE"]
    assert summary["lowest_total_cost_feasible_id"] == "INT-PM-SWAP"

    ranking = summary["decision_engine_ranking"]
    assert [r["intervention_id"] for r in ranking] == [
        "INT-PM-SWAP",
        "INT-THROTTLE",
        "INT-INFEASIBLE",
    ]
    assert ctx["disruption"]["authoritative_risk_severity"] == "critical"
    assert (
        ctx["disruption"]["authoritative_department"]
        == DEPARTMENT_BY_DISRUPTION[DisruptionType.MACHINE_FAILURE]
    )


def test_regression_rejects_only_feasible_hallucination_when_multiple_feasible(monkeypatch):
    """Regression test: reject 'only feasible' claim when 2 feasible interventions exist."""
    prediction, impact, interventions = _sample_inputs()
    hallucinated_payload = {
        "summary": "M-C1 shows high failure risk.",
        "likely_root_causes": ["Possible bearing degradation"],
        "recommended_intervention_id": "INT-PM-SWAP",
        "reasoning": "INT-PM-SWAP is the only feasible intervention available right now.",
        "urgency": "critical",
        "suggested_department": "Maintenance",
    }
    mock_client = _mock_openai_completion(json.dumps(hallucinated_payload))
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)

    assert diag.source == "deterministic_fallback"
    assert diag.validation_passed is False
    assert diag.fallback_reason is not None and "only feasible" in diag.fallback_reason.lower()
    assert "2 of 3 interventions feasible" in diag.recommendation.reasoning
    assert "INT-THROTTLE" in diag.recommendation.reasoning


def test_regression_rejects_execution_completed_claim(monkeypatch):
    """Verify recommendations claiming an action was already executed are rejected."""
    prediction, impact, interventions = _sample_inputs()
    payload = {
        "summary": "INT-PM-SWAP has been executed to protect LINE-C.",
        "likely_root_causes": ["Possible thermal overload"],
        "recommended_intervention_id": "INT-PM-SWAP",
        "reasoning": "Maintenance action already completed.",
        "urgency": "critical",
        "suggested_department": "Maintenance",
    }
    mock_client = _mock_openai_completion(json.dumps(payload))
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)

    assert diag.source == "deterministic_fallback"
    assert diag.validation_passed is False
    assert "already been executed" in (diag.fallback_reason or "").lower()


def test_authoritative_urgency_department_hypothesis_and_comparison_enforced(monkeypatch):
    """Verify urgency, department, hypothesis framing, and factual comparison are enforced deterministically."""
    prediction, impact, interventions = _sample_inputs()
    payload = {
        "summary": "M-C1 shows elevated temperature and vibration threatening LINE-C.",
        "likely_root_causes": ["Bearing wear on main spindle"],  # lacks hypothesis marker
        "recommended_intervention_id": "INT-PM-SWAP",
        "reasoning": "Bearing swap mitigates downtime before the 60-minute horizon.",
        "urgency": "low",  # mismatches CRITICAL prediction
        "suggested_department": "General Ops",  # non-standard department name
    }
    mock_client = _mock_openai_completion(json.dumps(payload))
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)

    assert diag.source == "nvidia_llm"
    assert diag.validation_passed is True
    assert diag.recommendation.urgency == RiskLevel.CRITICAL
    assert (
        diag.recommendation.suggested_department
        == DEPARTMENT_BY_DISRUPTION[DisruptionType.MACHINE_FAILURE]
    )
    assert "unverified" in diag.recommendation.likely_root_causes[0].lower()
    assert "2 of 3 interventions feasible" in diag.recommendation.reasoning
    assert "INT-THROTTLE" in diag.recommendation.reasoning


def test_human_review_required_cannot_be_approved():
    """Verify HUMAN_REVIEW_REQUIRED is rejected by approval guard."""
    assert can_approve_intervention_id(HUMAN_REVIEW_INTERVENTION_ID) is False
    assert can_approve_intervention_id("") is False
    assert can_approve_intervention_id("INT-PM-SWAP") is True


def test_transient_api_failure_is_not_cached_and_fingerprint_tracks_impact_changes(monkeypatch):
    """Verify transient timeouts never poison cache, and impact/intervention changes bust cache."""
    prediction, impact, interventions = _sample_inputs()
    req = httpx.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions")
    valid_payload = json.dumps(
        {
            "summary": "M-C1 thermal and vibration risk.",
            "likely_root_causes": ["Possible bearing degradation"],
            "recommended_intervention_id": "INT-PM-SWAP",
            "reasoning": "Fastest lowest-cost feasible mitigation.",
            "urgency": "critical",
            "suggested_department": "Predictive Maintenance & Line Operations",
        }
    )

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = [
        APITimeoutError(request=req),
        APITimeoutError(request=req),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=valid_payload))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=valid_payload))]),
    ]
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key", max_retries=1, cache_ttl_seconds=60.0)
    first = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)
    assert first.source == "deterministic_fallback"

    # Next call recovers immediately via NVIDIA LLM (fallback was not cached)
    second = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)
    assert second.source == "nvidia_llm"
    assert second.cached is False

    # Identical call hits cache
    third = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)
    assert third.cached is True

    # Impact change invalidates cache
    changed_impact = impact.model_copy(update={"estimated_financial_loss": 750000.0})
    fourth = generate_recommendation_with_diagnostics(
        prediction, changed_impact, interventions, config=cfg
    )
    assert fourth.cached is False

    # Short TTL expiration triggers fresh call
    clear_llm_caches()
    short_ttl_cfg = NvidiaLLMConfig(api_key="test-key", max_retries=0, cache_ttl_seconds=0.01)
    mock_client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=valid_payload))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=valid_payload))]),
    ]
    a = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=short_ttl_cfg)
    time.sleep(0.02)
    b = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=short_ttl_cfg)
    assert a.cached is False
    assert b.cached is False


def test_existing_model_artifacts_remain_compatible_and_smoke_demo_runs():
    """Verify persisted models still load cleanly and smoke_demo executes offline."""
    bundle = load_models()
    assert bundle.feature_count if hasattr(bundle, "feature_count") else len(bundle.feature_names) == 15
    run_smoke_demo(use_live_llm=False)
