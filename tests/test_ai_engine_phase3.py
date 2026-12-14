"""Phase 3 tests: NVIDIA Nemotron client, context builder, validation, fallback, and caching."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from openai import APITimeoutError

from ai_engine.llm import (
    DEFAULT_NVIDIA_BASE_URL,
    DEFAULT_NVIDIA_MODEL,
    HUMAN_REVIEW_INTERVENTION_ID,
    NvidiaLLMConfig,
    build_recommendation_context,
    clear_llm_caches,
    generate_recommendation,
    generate_recommendation_with_diagnostics,
    load_llm_config,
)
from shared.enums import DisruptionType, RiskLevel
from shared.schemas import (
    AIRecommendation,
    BusinessImpact,
    Intervention,
    PredictionResult,
)


@pytest.fixture(autouse=True)
def _isolate_llm_env(monkeypatch):
    """Ensure automated tests never consume real NVIDIA API credits or leak state."""
    clear_llm_caches()
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    monkeypatch.delenv("NVIDIA_MODEL", raising=False)
    monkeypatch.delenv("NVIDIA_TIMEOUT_SECONDS", raising=False)
    yield
    clear_llm_caches()


def _sample_inputs() -> tuple[PredictionResult, BusinessImpact, list[Intervention]]:
    now = datetime(2026, 12, 14, 8, 30, tzinfo=timezone.utc)
    prediction = PredictionResult(
        entity_id="M-C1",
        disruption_type=DisruptionType.MACHINE_FAILURE,
        probability=0.9029,
        anomaly_score=-0.1416,
        prediction_window_minutes=60,
        risk_level=RiskLevel.CRITICAL,
        contributing_factors=[
            "Elevated temperature at 86.7°C (trailing 30m mean 84.7°C)",
            "Rising temperature trend (+0.10°C/min over trailing 30m)",
            "Elevated RMS vibration at 5.28 mm/s (trailing 30m mean 5.01 mm/s)",
            "Anomalous telemetry pattern detected (Isolation Forest raw decision score: -0.1416; negative score indicates outlier, not failure probability)",
        ],
        timestamp=now,
    )
    impact = BusinessImpact(
        affected_production_lines=["LINE-C"],
        affected_customer_orders=["ORD-105"],
        estimated_downtime_hours=3.0,
        estimated_units_lost=420.0,
        estimated_financial_loss=510000.0,
        expected_financial_loss=460479.0,
    )
    interventions = [
        Intervention(
            intervention_id="INT-INFEASIBLE",
            title="Full Line C Rebuild",
            description="Requires specialized rotor assembly not in stock.",
            intervention_cost=40000.0,
            estimated_residual_loss=20000.0,
            estimated_total_cost=60000.0,
            estimated_savings=400479.0,
            estimated_delay_minutes=30,
            feasible=False,
            feasibility_reason="Spare rotor assembly out of stock.",
        ),
        Intervention(
            intervention_id="INT-PM-SWAP",
            title="Preventive Bearing Swap & Reroute",
            description="45-minute preventive swap on M-C1 while shifting urgent batch to M-C2.",
            intervention_cost=52000.0,
            estimated_residual_loss=68000.0,
            estimated_total_cost=120000.0,
            estimated_savings=340479.0,
            estimated_delay_minutes=45,
            feasible=True,
            feasibility_reason="Maintenance crew and spare bearings available.",
        ),
        Intervention(
            intervention_id="INT-THROTTLE",
            title="Throttle M-C1 Speed 25%",
            description="Slow feed rate until shift handover.",
            intervention_cost=15000.0,
            estimated_residual_loss=195000.0,
            estimated_total_cost=210000.0,
            estimated_savings=250479.0,
            estimated_delay_minutes=90,
            feasible=True,
            feasibility_reason="No spare parts needed.",
        ),
    ]
    return prediction, impact, interventions


def _mock_openai_completion(content: str) -> MagicMock:
    msg = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=msg)
    response = SimpleNamespace(choices=[choice])
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = response
    return mock_client


def test_environment_configuration_defaults_and_overrides(monkeypatch):
    """Verify env loading defaults and custom overrides without touching network."""
    cfg_default = load_llm_config()
    assert cfg_default.api_key == ""
    assert cfg_default.base_url == DEFAULT_NVIDIA_BASE_URL
    assert cfg_default.model == DEFAULT_NVIDIA_MODEL
    assert cfg_default.is_configured is False

    monkeypatch.setenv("NVIDIA_API_KEY", "test-placeholder-key")
    monkeypatch.setenv("NVIDIA_BASE_URL", "https://custom.nvidia.example/v1")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/custom-nemotron")
    monkeypatch.setenv("NVIDIA_TIMEOUT_SECONDS", "12.5")

    cfg_custom = load_llm_config()
    assert cfg_custom.is_configured is True
    assert cfg_custom.base_url == "https://custom.nvidia.example/v1"
    assert cfg_custom.model == "nvidia/custom-nemotron"
    assert cfg_custom.timeout_seconds == 12.5


def test_structured_context_separates_estimates_and_deterministic_impact():
    """Verify build_recommendation_context preserves provenance and excludes raw history."""
    prediction, impact, interventions = _sample_inputs()
    ctx = build_recommendation_context(prediction, impact, interventions)

    assert ctx["disruption"]["affected_entity"] == "M-C1"
    assert ctx["disruption"]["category"] == "machine_failure"
    assert ctx["model_estimates"]["failure_probability_estimate"] == 0.9029
    assert ctx["model_estimates"]["probability_interpretation"] == "uncalibrated_synthetic_model_estimate"
    assert ctx["model_estimates"]["raw_anomaly_score"] == -0.1416
    assert "not_probability" in ctx["model_estimates"]["anomaly_score_interpretation"] or "not_a_probability" in ctx["model_estimates"]["anomaly_score_interpretation"] or "not_probability" in ctx["model_estimates"]["anomaly_score_interpretation"].replace("_a_", "_")
    assert ctx["deterministic_business_impact_inr"]["estimated_financial_loss_inr"] == 510000.0
    assert len(ctx["evaluated_interventions"]) == 3
    assert "machine_readings" not in ctx


def test_valid_mocked_nvidia_response_with_markdown_fences(monkeypatch):
    """Verify valid JSON inside Markdown fences is parsed, validated, and returned."""
    prediction, impact, interventions = _sample_inputs()
    payload = {
        "summary": "M-C1 shows elevated thermal and vibration drift threatening Line C and ORD-105.",
        "likely_root_causes": [
            "Bearing degradation indicated by 86.7°C temperature and 5.28 mm/s RMS vibration",
            "Slowing cycle-time trend (+0.042 s/min) under load",
        ],
        "recommended_intervention_id": "INT-PM-SWAP",
        "reasoning": "INT-PM-SWAP achieves the lowest feasible total cost (₹1,20,000) and saves ₹3,40,479.",
        "urgency": "critical",
        "suggested_department": "Predictive Maintenance & Line C Operations",
    }
    wrapped = f"<think>Checking feasibility...</think>\n```json\n{json.dumps(payload)}\n```"
    mock_client = _mock_openai_completion(wrapped)
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(
        prediction, impact, interventions, config=cfg
    )
    assert diag.source == "nvidia_llm"
    assert diag.validation_passed is True
    assert diag.cached is False
    assert isinstance(diag.recommendation, AIRecommendation)
    assert diag.recommendation.recommended_intervention_id == "INT-PM-SWAP"
    assert diag.recommendation.urgency == RiskLevel.CRITICAL


def test_missing_api_key_uses_deterministic_fallback(monkeypatch):
    """Verify missing NVIDIA_API_KEY skips API calls and uses lowest-cost feasible fallback."""
    prediction, impact, interventions = _sample_inputs()
    spy_client = MagicMock()
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", spy_client)

    diag = generate_recommendation_with_diagnostics(prediction, impact, interventions)
    assert spy_client.call_count == 0
    assert diag.source == "deterministic_fallback"
    assert diag.fallback_reason == "nvidia_api_key_missing"
    assert diag.recommendation.recommended_intervention_id == "INT-PM-SWAP"
    assert diag.recommendation.urgency == RiskLevel.CRITICAL


@pytest.mark.parametrize(
    "raw_response",
    [
        "not valid json at all",
        json.dumps({"summary": "Missing other required keys"}),
        json.dumps(
            {
                "summary": "Bad intervention id",
                "likely_root_causes": ["Bearing wear"],
                "recommended_intervention_id": "INT-DOES-NOT-EXIST",
                "reasoning": "Invented ID",
                "urgency": "high",
                "suggested_department": "Maintenance",
            }
        ),
        json.dumps(
            {
                "summary": "Infeasible intervention chosen",
                "likely_root_causes": ["Bearing wear"],
                "recommended_intervention_id": "INT-INFEASIBLE",
                "reasoning": "Picked infeasible option",
                "urgency": "high",
                "suggested_department": "Maintenance",
            }
        ),
    ],
)
def test_invalid_llm_outputs_trigger_deterministic_fallback(monkeypatch, raw_response):
    """Verify malformed JSON, schema violations, invalid IDs, and infeasible IDs fall back safely."""
    prediction, impact, interventions = _sample_inputs()
    mock_client = _mock_openai_completion(raw_response)
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(
        prediction, impact, interventions, config=cfg
    )
    assert diag.source == "deterministic_fallback"
    assert diag.validation_passed is False
    assert diag.recommendation.recommended_intervention_id == "INT-PM-SWAP"


def test_api_timeout_retries_once_then_falls_back(monkeypatch):
    """Verify transient API timeouts retry at most once before deterministic fallback."""
    prediction, impact, interventions = _sample_inputs()
    mock_client = MagicMock()
    req = httpx.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions")
    mock_client.chat.completions.create.side_effect = APITimeoutError(request=req)
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key", max_retries=1)
    diag = generate_recommendation_with_diagnostics(
        prediction, impact, interventions, config=cfg
    )
    assert mock_client.chat.completions.create.call_count == 2
    assert diag.source == "deterministic_fallback"
    assert diag.fallback_reason is not None and "api_timeout" in diag.fallback_reason
    assert diag.recommendation.recommended_intervention_id == "INT-PM-SWAP"


def test_no_feasible_interventions_recommends_human_review(monkeypatch):
    """Verify absence of feasible interventions returns human review guidance without API calls."""
    prediction, impact, interventions = _sample_inputs()
    only_infeasible = [interventions[0]]
    spy_client = MagicMock()
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", spy_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    diag = generate_recommendation_with_diagnostics(
        prediction, impact, only_infeasible, config=cfg
    )
    assert spy_client.call_count == 0
    assert diag.source == "deterministic_fallback"
    assert diag.fallback_reason == "no_feasible_interventions"
    assert diag.recommendation.recommended_intervention_id == HUMAN_REVIEW_INTERVENTION_ID
    assert "human review" in diag.recommendation.summary.lower()


def test_recommendation_caching_and_invalidation_on_state_change(monkeypatch):
    """Verify identical requests hit cache while changed operational conditions invoke fresh analysis."""
    prediction, impact, interventions = _sample_inputs()
    payload = {
        "summary": "Cached summary for M-C1.",
        "likely_root_causes": ["Elevated temperature and vibration"],
        "recommended_intervention_id": "INT-PM-SWAP",
        "reasoning": "Lowest total cost among feasible actions.",
        "urgency": "critical",
        "suggested_department": "Predictive Maintenance",
    }
    mock_client = _mock_openai_completion(json.dumps(payload))
    monkeypatch.setattr("ai_engine.llm._get_nvidia_client", lambda _cfg: mock_client)

    cfg = NvidiaLLMConfig(api_key="test-key")
    first = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)
    second = generate_recommendation_with_diagnostics(prediction, impact, interventions, config=cfg)
    assert first.cached is False
    assert second.cached is True
    assert mock_client.chat.completions.create.call_count == 1

    # Meaningful change in probability invalidates cache
    changed_prediction = prediction.model_copy(update={"probability": 0.62, "risk_level": RiskLevel.HIGH})
    third = generate_recommendation_with_diagnostics(
        changed_prediction, impact, interventions, config=cfg
    )
    assert third.cached is False
    assert mock_client.chat.completions.create.call_count == 2

    # Public generate_recommendation wrapper returns valid AIRecommendation
    direct = generate_recommendation(prediction, impact, interventions, config=cfg)
    assert isinstance(direct, AIRecommendation)
    assert direct.recommended_intervention_id == "INT-PM-SWAP"
