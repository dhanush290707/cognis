"""Generative AI recommendation engine via NVIDIA OpenAI-compatible SDK.

Provides grounded manufacturing operations analysis, plausible root-cause
hypotheses, and authoritative intervention selection using NVIDIA Nemotron
(via ``openai.OpenAI``).

Design & Reliability Guarantees:
- Deterministic decision-engine numbers (feasibility, ranking, INR costs,
  savings, delays) are authoritative; factual intervention comparisons are
  generated programmatically from supplied ``Intervention`` objects.
- Schema validation alone does NOT guarantee factual accuracy; additional
  grounding checks reject unsupported feasibility claims (e.g. claiming an
  action is the "only feasible" option when multiple feasible options exist)
  and execution-completed hallucinations.
- ``urgency`` and ``suggested_department`` are mapped authoritatively from
  ``prediction.risk_level`` and ``prediction.disruption_type``.
- Transient API or validation failures fall back deterministically and are
  never cached indefinitely.
- ``HUMAN_REVIEW_REQUIRED`` is never an executable or approvable intervention.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from pydantic import ValidationError

from shared.enums import DisruptionType, RiskLevel
from shared.schemas import (
    AIRecommendation,
    BusinessImpact,
    Intervention,
    PredictionResult,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Load .env once at import time with override=False so process env & test monkeypatches win.
load_dotenv(PROJECT_ROOT / ".env", override=False)

DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NVIDIA_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_REQUEST_TIMEOUT_SECONDS = 20.0
DEFAULT_TEMPERATURE = 0.1
DEFAULT_MAX_TOKENS = 700
DEFAULT_CACHE_TTL_SECONDS = 300.0
MAX_CACHE_ENTRIES = 256
HUMAN_REVIEW_INTERVENTION_ID = "HUMAN_REVIEW_REQUIRED"

RecommendationSource = Literal["nvidia_llm", "deterministic_fallback"]

SYSTEM_PROMPT = (
    "You are Cognis, a manufacturing operations intelligence analyst. "
    "Analyze the supplied disruption context and return ONLY a single valid JSON object "
    "with exact keys: summary, likely_root_causes, recommended_intervention_id, "
    "reasoning, urgency, suggested_department.\n"
    "Strict Grounding Rules:\n"
    "- Use the LLM primarily for contextual explanation and plausible root-cause hypotheses.\n"
    "- Treat intervention_summary (total_intervention_count, feasible_intervention_count, "
    "feasible_intervention_ids, infeasible_intervention_ids, lowest_total_cost_feasible_id, "
    "and decision_engine_ranking) as authoritative.\n"
    "- NEVER claim an option is the 'only feasible' or 'sole feasible' intervention when "
    "feasible_intervention_count > 1.\n"
    "- NEVER alter, invert, or recalculate supplied INR costs, savings, delays, or rankings.\n"
    "- Select ONE existing intervention_id from feasible_intervention_ids. NEVER invent an ID "
    "or select from infeasible_intervention_ids.\n"
    "- Set urgency equal to disruption.authoritative_risk_severity and suggested_department "
    "equal to disruption.authoritative_department.\n"
    "- Treat Isolation Forest scores strictly as raw anomaly scores (negative = outlier), "
    "NEVER as failure probabilities. Treat ML probabilities as synthetic-model estimates.\n"
    "- Phrase all likely_root_causes as plausible/suspected hypotheses requiring verification, "
    "never confirmed diagnoses.\n"
    "- NEVER invent sensor readings, machines, or orders, and NEVER state that any intervention "
    "has already been executed or applied."
)

DEPARTMENT_BY_DISRUPTION: dict[DisruptionType, str] = {
    DisruptionType.MACHINE_FAILURE: "Predictive Maintenance & Line Operations",
    DisruptionType.MATERIAL_SHORTAGE: "Supply Chain & Inventory Control",
    DisruptionType.WORKFORCE_SHORTAGE: "Shift Operations & Workforce Planning",
    DisruptionType.QUALITY_DEVIATION: "Quality Assurance & Process Engineering",
}

URGENCY_BY_RISK: dict[RiskLevel, RiskLevel] = {
    RiskLevel.LOW: RiskLevel.LOW,
    RiskLevel.MEDIUM: RiskLevel.MEDIUM,
    RiskLevel.HIGH: RiskLevel.HIGH,
    RiskLevel.CRITICAL: RiskLevel.CRITICAL,
}

_ONLY_FEASIBLE_PATTERN = re.compile(
    r"\b(only|sole)\s+(available\s+)?feasible\b|\bno\s+other\s+feasible\b",
    flags=re.IGNORECASE,
)
_EXECUTED_ACTION_PATTERN = re.compile(
    r"\b(has|have|was|were|already)\s+(been\s+)?(executed|completed|applied|deployed|dispatched|performed)\b",
    flags=re.IGNORECASE,
)
_HYPOTHESIS_MARKERS = (
    "possible",
    "potential",
    "plausible",
    "suspected",
    "likely",
    "may ",
    "might ",
    "could ",
    "hypothesis",
    "unverified",
    "consistent with",
)


@dataclass(frozen=True)
class NvidiaLLMConfig:
    """Runtime configuration for NVIDIA OpenAI-compatible chat completions."""

    api_key: str
    base_url: str = DEFAULT_NVIDIA_BASE_URL
    model: str = DEFAULT_NVIDIA_MODEL
    timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS
    max_retries: int = 1
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS
    cache_ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key.strip())


@dataclass(frozen=True)
class RecommendationResult:
    """Backward-compatible diagnostic wrapper around ``AIRecommendation``."""

    recommendation: AIRecommendation
    source: RecommendationSource
    cached: bool
    model_name: str | None
    latency_ms: float | None
    fallback_reason: str | None
    validation_passed: bool


@dataclass(frozen=True)
class _CacheEntry:
    result: RecommendationResult
    stored_at_monotonic: float


_CLIENT_LOCK = threading.Lock()
_CLIENT_CACHE: dict[tuple[str, float, str], OpenAI] = {}

_REC_LOCK = threading.Lock()
_RECOMMENDATION_CACHE: OrderedDict[str, _CacheEntry] = OrderedDict()


def clear_llm_caches() -> None:
    """Clear cached OpenAI clients and cached recommendation responses."""
    with _CLIENT_LOCK:
        _CLIENT_CACHE.clear()
    with _REC_LOCK:
        _RECOMMENDATION_CACHE.clear()


def can_approve_intervention_id(intervention_id: str) -> bool:
    """Return True only if an intervention ID represents an approvable operational action."""
    cleaned = (intervention_id or "").strip()
    return bool(cleaned) and cleaned != HUMAN_REVIEW_INTERVENTION_ID


def load_llm_config() -> NvidiaLLMConfig:
    """Read NVIDIA API settings from environment variables with safe defaults."""
    api_key = (os.getenv("NVIDIA_API_KEY") or "").strip()
    base_url = (os.getenv("NVIDIA_BASE_URL") or "").strip() or DEFAULT_NVIDIA_BASE_URL
    model = (os.getenv("NVIDIA_MODEL") or "").strip() or DEFAULT_NVIDIA_MODEL

    raw_timeout = (os.getenv("NVIDIA_TIMEOUT_SECONDS") or "").strip()
    timeout = DEFAULT_REQUEST_TIMEOUT_SECONDS
    if raw_timeout:
        try:
            parsed = float(raw_timeout)
            if parsed > 0:
                timeout = parsed
        except ValueError:
            logger.warning(
                "Invalid NVIDIA_TIMEOUT_SECONDS=%r; using default %.1fs.",
                raw_timeout,
                timeout,
            )

    return NvidiaLLMConfig(
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout_seconds=timeout,
    )


def _get_nvidia_client(config: NvidiaLLMConfig) -> OpenAI:
    """Lazily initialize and cache an OpenAI client without logging credentials."""
    key_digest = hashlib.sha256(config.api_key.encode("utf-8")).hexdigest()[:16]
    cache_key = (config.base_url, config.timeout_seconds, key_digest)
    with _CLIENT_LOCK:
        client = _CLIENT_CACHE.get(cache_key)
        if client is None:
            client = OpenAI(
                api_key=config.api_key,
                base_url=config.base_url,
                timeout=config.timeout_seconds,
                max_retries=0,
            )
            _CLIENT_CACHE[cache_key] = client
        return client


def _rank_interventions_deterministically(
    interventions: list[Intervention],
) -> list[Intervention]:
    """Rank feasible interventions first by lowest total cost, then highest savings."""
    return sorted(
        interventions,
        key=lambda item: (
            0 if item.feasible else 1,
            item.estimated_total_cost,
            -item.estimated_savings,
            item.estimated_delay_minutes,
            item.intervention_id,
        ),
    )


def build_factual_intervention_comparison(
    selected: Intervention,
    interventions: list[Intervention],
    impact: BusinessImpact,
) -> str:
    """Generate an authoritative factual comparison strictly from supplied objects."""
    ranked = _rank_interventions_deterministically(interventions)
    feasible = [item for item in ranked if item.feasible]
    infeasible = [item for item in ranked if not item.feasible]
    best_feasible = feasible[0] if feasible else None

    lines_str = ", ".join(impact.affected_production_lines) or "unspecified lines"
    orders_str = ", ".join(impact.affected_customer_orders) or "no linked orders"

    parts: list[str] = [
        (
            f"Decision-engine comparison ({len(feasible)} of {len(interventions)} interventions feasible): "
            f"selected {selected.intervention_id} ('{selected.title}') has intervention cost "
            f"₹{selected.intervention_cost:,.0f}, residual loss ₹{selected.estimated_residual_loss:,.0f}, "
            f"total cost ₹{selected.estimated_total_cost:,.0f}, estimated net savings "
            f"₹{selected.estimated_savings:,.0f}, and {selected.estimated_delay_minutes} min delay."
        ),
        (
            f"Baseline unmitigated impact covers {lines_str} (orders: {orders_str}) with "
            f"{impact.estimated_downtime_hours:.1f}h downtime, {impact.estimated_units_lost:.0f} units lost, "
            f"and ₹{impact.estimated_financial_loss:,.0f} estimated loss."
        ),
    ]

    other_feasible = [item for item in feasible if item.intervention_id != selected.intervention_id]
    if other_feasible:
        alt_summaries = "; ".join(
            f"{item.intervention_id} ('{item.title}': total cost ₹{item.estimated_total_cost:,.0f}, "
            f"savings ₹{item.estimated_savings:,.0f}, delay {item.estimated_delay_minutes} min)"
            for item in other_feasible
        )
        parts.append(f"Other feasible option(s): {alt_summaries}.")

    if best_feasible is not None and best_feasible.intervention_id != selected.intervention_id:
        parts.append(
            f"Lowest-cost feasible option per decision ranking is {best_feasible.intervention_id} "
            f"(total cost ₹{best_feasible.estimated_total_cost:,.0f})."
        )

    if infeasible:
        inf_ids = ", ".join(item.intervention_id for item in infeasible)
        parts.append(f"Infeasible option(s) excluded: {inf_ids}.")

    return " ".join(parts)


def build_recommendation_context(
    prediction: PredictionResult,
    impact: BusinessImpact,
    interventions: list[Intervention],
) -> dict[str, Any]:
    """Build a structured JSON context with authoritative intervention metadata."""
    ranked = _rank_interventions_deterministically(interventions)
    feasible = [item for item in ranked if item.feasible]
    infeasible = [item for item in ranked if not item.feasible]
    lowest_cost_feasible_id = feasible[0].intervention_id if feasible else None

    authoritative_department = DEPARTMENT_BY_DISRUPTION.get(
        prediction.disruption_type, "Plant Operations & Reliability"
    )
    authoritative_urgency = URGENCY_BY_RISK[prediction.risk_level].value

    return {
        "disruption": {
            "category": prediction.disruption_type.value,
            "affected_entity": prediction.entity_id,
            "authoritative_risk_severity": prediction.risk_level.value,
            "authoritative_urgency": authoritative_urgency,
            "authoritative_department": authoritative_department,
            "prediction_horizon_minutes": prediction.prediction_window_minutes,
        },
        "model_estimates": {
            "failure_probability_estimate": prediction.probability,
            "probability_interpretation": (
                "uncalibrated_synthetic_model_estimate"
                if prediction.probability is not None
                else "not_applicable_deterministic_rule"
            ),
            "raw_anomaly_score": prediction.anomaly_score,
            "anomaly_score_interpretation": (
                "raw_isolation_forest_decision_score_negative_is_outlier_not_probability"
                if prediction.anomaly_score is not None
                else None
            ),
        },
        "observed_evidence_and_factors": list(prediction.contributing_factors),
        "deterministic_business_impact_inr": {
            "affected_production_lines": list(impact.affected_production_lines),
            "affected_customer_orders": list(impact.affected_customer_orders),
            "estimated_downtime_hours": impact.estimated_downtime_hours,
            "estimated_units_lost": impact.estimated_units_lost,
            "estimated_financial_loss_inr": impact.estimated_financial_loss,
            "expected_financial_loss_inr": impact.expected_financial_loss,
        },
        "intervention_summary": {
            "total_intervention_count": len(interventions),
            "feasible_intervention_count": len(feasible),
            "infeasible_intervention_count": len(infeasible),
            "feasible_intervention_ids": [item.intervention_id for item in feasible],
            "infeasible_intervention_ids": [item.intervention_id for item in infeasible],
            "lowest_total_cost_feasible_id": lowest_cost_feasible_id,
            "decision_engine_ranking": [
                {
                    "rank": idx + 1,
                    "intervention_id": item.intervention_id,
                    "feasible": item.feasible,
                    "estimated_total_cost_inr": item.estimated_total_cost,
                    "estimated_savings_inr": item.estimated_savings,
                    "estimated_delay_minutes": item.estimated_delay_minutes,
                }
                for idx, item in enumerate(ranked)
            ],
        },
        "evaluated_interventions": [
            {
                "intervention_id": item.intervention_id,
                "title": item.title,
                "description": item.description,
                "feasible": item.feasible,
                "feasibility_reason": item.feasibility_reason,
                "intervention_cost_inr": item.intervention_cost,
                "estimated_residual_loss_inr": item.estimated_residual_loss,
                "estimated_total_cost_inr": item.estimated_total_cost,
                "estimated_savings_inr": item.estimated_savings,
                "estimated_delay_minutes": item.estimated_delay_minutes,
            }
            for item in ranked
        ],
    }


def _compute_context_fingerprint(
    context: dict[str, Any],
    config: NvidiaLLMConfig,
) -> str:
    """Compute a stable SHA-256 fingerprint for operational state and LLM config."""
    payload = {
        "context": context,
        "model": config.model,
        "base_url": config.base_url,
        "configured": config.is_configured,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Defensively strip reasoning blocks/markdown fences and parse a JSON object."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()

    fence_match = re.search(
        r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE
    )
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        parsed = json.loads(cleaned[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON must be an object.")
    return parsed


def _normalize_hypothesis_root_causes(causes: list[str]) -> list[str]:
    """Ensure every root cause is framed as an unverified hypothesis rather than a diagnosis."""
    normalized: list[str] = []
    for cause in causes:
        text = cause.strip()
        if not text:
            continue
        lowered = text.lower()
        if any(marker in lowered for marker in _HYPOTHESIS_MARKERS):
            normalized.append(text)
        else:
            normalized.append(f"Possible hypothesis (unverified): {text}")
    return normalized


def _validate_and_ground_recommendation(
    payload: dict[str, Any],
    prediction: PredictionResult,
    impact: BusinessImpact,
    interventions: list[Intervention],
) -> AIRecommendation:
    """Validate LLM JSON, reject unsupported grounding claims, and enforce authoritative fields."""
    rec = AIRecommendation.model_validate(payload)

    if not rec.summary.strip() or not rec.reasoning.strip() or not rec.suggested_department.strip():
        raise ValueError("AIRecommendation text fields must not be empty.")
    if not rec.likely_root_causes:
        raise ValueError("AIRecommendation.likely_root_causes must contain at least one item.")

    by_id = {item.intervention_id: item for item in interventions}
    chosen = by_id.get(rec.recommended_intervention_id)
    if chosen is None or not can_approve_intervention_id(rec.recommended_intervention_id):
        raise ValueError(
            f"Recommended intervention_id '{rec.recommended_intervention_id}' "
            "does not exist in supplied interventions."
        )
    if not chosen.feasible:
        raise ValueError(
            f"Recommended intervention_id '{rec.recommended_intervention_id}' is marked infeasible."
        )

    feasible_count = sum(1 for item in interventions if item.feasible)
    combined_text = f"{rec.summary}\n{rec.reasoning}"
    if feasible_count > 1 and _ONLY_FEASIBLE_PATTERN.search(combined_text):
        raise ValueError(
            f"Unsupported grounding claim: LLM stated 'only feasible' when {feasible_count} "
            "feasible interventions exist."
        )
    if _EXECUTED_ACTION_PATTERN.search(combined_text):
        raise ValueError(
            "Unsupported grounding claim: LLM claimed an intervention has already been executed."
        )

    # Keep deterministic calculations and schema mappings authoritative.
    authoritative_urgency = URGENCY_BY_RISK[prediction.risk_level]
    authoritative_department = DEPARTMENT_BY_DISRUPTION.get(
        prediction.disruption_type, "Plant Operations & Reliability"
    )
    factual_comparison = build_factual_intervention_comparison(chosen, interventions, impact)
    grounded_causes = _normalize_hypothesis_root_causes(rec.likely_root_causes)
    if not grounded_causes:
        raise ValueError("AIRecommendation.likely_root_causes contained only blank entries.")

    contextual_note = rec.reasoning.strip()
    grounded_reasoning = f"{factual_comparison} Context rationale: {contextual_note}"

    return AIRecommendation(
        summary=rec.summary.strip(),
        likely_root_causes=grounded_causes,
        recommended_intervention_id=chosen.intervention_id,
        reasoning=grounded_reasoning,
        urgency=authoritative_urgency,
        suggested_department=authoritative_department,
    )


def build_deterministic_fallback(
    prediction: PredictionResult,
    impact: BusinessImpact,
    interventions: list[Intervention],
    *,
    reason: str | None = None,
) -> AIRecommendation:
    """Construct an explainable, constraint-respecting recommendation without an LLM."""
    ranked = _rank_interventions_deterministically(interventions)
    feasible = [item for item in ranked if item.feasible]
    department = DEPARTMENT_BY_DISRUPTION.get(
        prediction.disruption_type, "Plant Operations & Reliability"
    )
    urgency = URGENCY_BY_RISK[prediction.risk_level]

    factors = list(prediction.contributing_factors) or [
        "Insufficient telemetry contributing factors recorded; manual inspection advised."
    ]
    lines_str = ", ".join(impact.affected_production_lines) or "unspecified lines"
    orders_str = ", ".join(impact.affected_customer_orders) or "no linked orders"

    if prediction.probability is not None:
        prob_clause = (
            f"estimated synthetic-model score {prediction.probability:.0%} "
            f"within {prediction.prediction_window_minutes} min"
        )
    else:
        prob_clause = (
            f"deterministic operational detection ({prediction.prediction_window_minutes}-min horizon; "
            "no ML failure probability)"
        )

    if feasible:
        best = feasible[0]
        summary = (
            f"{prediction.risk_level.value.upper()} {prediction.disruption_type.value.replace('_', ' ')} "
            f"risk on {prediction.entity_id} ({prob_clause}); "
            f"recommend '{best.title}' ({best.intervention_id})."
        )
        factual = build_factual_intervention_comparison(best, interventions, impact)
        reasoning = (
            f"{factual} Selected {best.intervention_id} as the lowest-cost feasible action. "
            "Root causes remain unverified hypotheses pending physical inspection."
        )
        recommended_id = best.intervention_id
    else:
        summary = (
            f"{prediction.risk_level.value.upper()} {prediction.disruption_type.value.replace('_', ' ')} "
            f"risk on {prediction.entity_id} ({prob_clause}); no feasible automated intervention available — "
            "immediate human review required."
        )
        infeasible_notes = "; ".join(
            f"{item.intervention_id}: {item.feasibility_reason}" for item in interventions[:3]
        )
        reasoning = (
            f"0 of {len(interventions)} pre-evaluated interventions are currently feasible for "
            f"{prediction.entity_id} (impacting {lines_str}, orders: {orders_str}, estimated unmitigated loss "
            f"₹{impact.estimated_financial_loss:,.0f}). "
            + (f"Constraint blockers: {infeasible_notes}. " if infeasible_notes else "")
            + f"{HUMAN_REVIEW_INTERVENTION_ID} cannot be auto-approved or executed; escalate immediately "
            "for manual operational review."
        )
        recommended_id = HUMAN_REVIEW_INTERVENTION_ID

    root_causes = [
        f"Suspected hypothesis (unverified without physical inspection): {factor}"
        for factor in factors[:4]
    ]
    if reason:
        logger.info("Using deterministic recommendation fallback: %s", reason)

    return AIRecommendation(
        summary=summary,
        likely_root_causes=root_causes,
        recommended_intervention_id=recommended_id,
        reasoning=reasoning,
        urgency=urgency,
        suggested_department=department,
    )


def _invoke_nvidia_chat(
    client: OpenAI,
    config: NvidiaLLMConfig,
    context: dict[str, Any],
) -> tuple[str, float]:
    """Call NVIDIA chat completions with at most one transient retry."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Analyze this Cognis disruption context and return the JSON recommendation:\n"
                + json.dumps(context, separators=(",", ":"))
            ),
        },
    ]

    use_response_format = True
    use_disable_thinking = "nemotron" in config.model.lower()
    max_attempts = 1 + max(0, min(1, config.max_retries))
    last_exc: Exception | None = None

    for attempt in range(max_attempts):
        t_start = time.perf_counter()
        try:
            kwargs: dict[str, Any] = {
                "model": config.model,
                "messages": messages,
                "temperature": config.temperature,
                "max_tokens": (
                    config.max_tokens if use_disable_thinking else max(config.max_tokens, 2048)
                ),
            }
            if use_response_format:
                kwargs["response_format"] = {"type": "json_object"}
            if use_disable_thinking:
                kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

            response = client.chat.completions.create(**kwargs)
            latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            content = response.choices[0].message.content if response.choices else None
            if not content or not content.strip():
                raise ValueError("NVIDIA API returned empty completion content.")
            return content, latency_ms
        except BadRequestError as exc:
            err_lower = str(exc).lower()
            if use_disable_thinking and (
                "chat_template_kwargs" in err_lower or "extra_body" in err_lower
            ):
                use_disable_thinking = False
                last_exc = exc
                continue
            if use_response_format and "response_format" in err_lower:
                use_response_format = False
                last_exc = exc
                continue
            raise
        except (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError) as exc:
            last_exc = exc
            if attempt + 1 < max_attempts:
                logger.warning(
                    "Transient NVIDIA API error (%s); retrying once.",
                    type(exc).__name__,
                )
                continue
            raise

    assert last_exc is not None
    raise last_exc


def generate_recommendation_with_diagnostics(
    prediction: PredictionResult,
    impact: BusinessImpact,
    interventions: list[Intervention],
    *,
    use_cache: bool = True,
    config: NvidiaLLMConfig | None = None,
) -> RecommendationResult:
    """Generate a validated ``AIRecommendation`` with source, cache, and latency metadata.

    Transient API errors, timeouts, and validation failures are NEVER cached, so
    subsequent calls recover immediately once the upstream API stabilizes.
    """
    resolved_config = config if config is not None else load_llm_config()
    context = build_recommendation_context(prediction, impact, interventions)
    fingerprint = _compute_context_fingerprint(context, resolved_config)

    if use_cache:
        now_mono = time.monotonic()
        with _REC_LOCK:
            entry = _RECOMMENDATION_CACHE.get(fingerprint)
            if entry is not None:
                if (now_mono - entry.stored_at_monotonic) <= resolved_config.cache_ttl_seconds:
                    _RECOMMENDATION_CACHE.move_to_end(fingerprint)
                    cached = entry.result
                    return RecommendationResult(
                        recommendation=cached.recommendation,
                        source=cached.source,
                        cached=True,
                        model_name=cached.model_name,
                        latency_ms=0.0,
                        fallback_reason=cached.fallback_reason,
                        validation_passed=cached.validation_passed,
                    )
                del _RECOMMENDATION_CACHE[fingerprint]

    def _store_cache(result: RecommendationResult) -> RecommendationResult:
        if not use_cache:
            return result
        with _REC_LOCK:
            _RECOMMENDATION_CACHE[fingerprint] = _CacheEntry(
                result=result,
                stored_at_monotonic=time.monotonic(),
            )
            _RECOMMENDATION_CACHE.move_to_end(fingerprint)
            while len(_RECOMMENDATION_CACHE) > MAX_CACHE_ENTRIES:
                _RECOMMENDATION_CACHE.popitem(last=False)
        return result

    feasible_interventions = [item for item in interventions if item.feasible]
    if not feasible_interventions:
        fallback_rec = build_deterministic_fallback(
            prediction,
            impact,
            interventions,
            reason="no_feasible_interventions",
        )
        return _store_cache(
            RecommendationResult(
                recommendation=fallback_rec,
                source="deterministic_fallback",
                cached=False,
                model_name=None,
                latency_ms=0.0,
                fallback_reason="no_feasible_interventions",
                validation_passed=True,
            )
        )

    if not resolved_config.is_configured:
        fallback_rec = build_deterministic_fallback(
            prediction,
            impact,
            interventions,
            reason="nvidia_api_key_missing",
        )
        return _store_cache(
            RecommendationResult(
                recommendation=fallback_rec,
                source="deterministic_fallback",
                cached=False,
                model_name=None,
                latency_ms=0.0,
                fallback_reason="nvidia_api_key_missing",
                validation_passed=True,
            )
        )

    try:
        client = _get_nvidia_client(resolved_config)
        raw_content, latency_ms = _invoke_nvidia_chat(client, resolved_config, context)
        parsed = _extract_json_payload(raw_content)
        validated_rec = _validate_and_ground_recommendation(
            parsed,
            prediction,
            impact,
            interventions,
        )
        logger.info(
            "Generated grounded NVIDIA recommendation for entity=%s model=%s latency_ms=%.1f",
            prediction.entity_id,
            resolved_config.model,
            latency_ms,
        )
        return _store_cache(
            RecommendationResult(
                recommendation=validated_rec,
                source="nvidia_llm",
                cached=False,
                model_name=resolved_config.model,
                latency_ms=latency_ms,
                fallback_reason=None,
                validation_passed=True,
            )
        )
    except (APITimeoutError, TimeoutError) as exc:
        reason = f"api_timeout: {type(exc).__name__}"
        logger.warning(
            "NVIDIA API timeout for entity=%s (%s); returning uncached fallback.",
            prediction.entity_id,
            type(exc).__name__,
        )
        fallback_rec = build_deterministic_fallback(prediction, impact, interventions, reason=reason)
        return RecommendationResult(
            recommendation=fallback_rec,
            source="deterministic_fallback",
            cached=False,
            model_name=resolved_config.model,
            latency_ms=None,
            fallback_reason=reason,
            validation_passed=False,
        )
    except (APIError, APIConnectionError) as exc:
        reason = f"api_error: {type(exc).__name__}"
        logger.warning(
            "NVIDIA API call failed for entity=%s (%s); returning uncached fallback.",
            prediction.entity_id,
            type(exc).__name__,
        )
        fallback_rec = build_deterministic_fallback(prediction, impact, interventions, reason=reason)
        return RecommendationResult(
            recommendation=fallback_rec,
            source="deterministic_fallback",
            cached=False,
            model_name=resolved_config.model,
            latency_ms=None,
            fallback_reason=reason,
            validation_passed=False,
        )
    except (json.JSONDecodeError, ValidationError, ValueError) as exc:
        reason = f"validation_or_parse_error: {exc}"
        logger.warning(
            "Invalid or ungrounded NVIDIA recommendation payload for entity=%s: %s",
            prediction.entity_id,
            exc,
        )
        fallback_rec = build_deterministic_fallback(prediction, impact, interventions, reason=reason)
        return RecommendationResult(
            recommendation=fallback_rec,
            source="deterministic_fallback",
            cached=False,
            model_name=resolved_config.model,
            latency_ms=None,
            fallback_reason=reason,
            validation_passed=False,
        )
    except Exception as exc:
        reason = f"unexpected_llm_error: {type(exc).__name__}"
        logger.warning(
            "Unexpected LLM error for entity=%s (%s); returning uncached fallback.",
            prediction.entity_id,
            type(exc).__name__,
        )
        fallback_rec = build_deterministic_fallback(prediction, impact, interventions, reason=reason)
        return RecommendationResult(
            recommendation=fallback_rec,
            source="deterministic_fallback",
            cached=False,
            model_name=resolved_config.model,
            latency_ms=None,
            fallback_reason=reason,
            validation_passed=False,
        )


def generate_recommendation(
    prediction: PredictionResult,
    impact: BusinessImpact,
    interventions: list[Intervention],
    *,
    use_cache: bool = True,
    config: NvidiaLLMConfig | None = None,
) -> AIRecommendation:
    """Generate structured operational root-cause analysis and action guidance."""
    return generate_recommendation_with_diagnostics(
        prediction=prediction,
        impact=impact,
        interventions=interventions,
        use_cache=use_cache,
        config=config,
    ).recommendation
