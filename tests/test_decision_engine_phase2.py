"""Unit and edge-case tests for Decision Engine Phase 2 (What-if Simulation & Ranking).

Covers:
- Candidate intervention catalogs for all 5 disruption categories.
- Constraint-based feasibility evaluation (spare capacity, compatible materials,
  surplus workforce, staffing ratios, missing entities, and no-feasible states).
- Canonical financial identities (total = cost + residual; savings = baseline - total)
  including unclamped negative savings.
- Deterministic ranking and stable intervention IDs across identical calls.
- Non-mutation of input PlantSnapshot.
- Critical-risk no-action baseline handling and AIRecommendation compatibility
  with mocked NVIDIA LLM calls.
"""

from __future__ import annotations

import json
from datetime import timedelta
from unittest.mock import patch

import pytest

from backend.services.orchestrator import build_mock_snapshot
from decision_engine.config import DecisionEngineConfig
from decision_engine.impact import calculate_business_impact
from decision_engine.what_if import (
    rank_interventions,
    select_best_intervention,
    simulate_interventions,
)
from shared.enums import (
    DisruptionType,
    MachineStatus,
    RiskLevel,
)
from shared.schemas import (
    AIRecommendation,
    Intervention,
    InventoryStatus,
    PredictionResult,
    WorkforceStatus,
)


def _pred(
    entity_id: str,
    disruption_type: DisruptionType,
    *,
    probability: float | None = None,
    anomaly_score: float | None = None,
    risk_level: RiskLevel = RiskLevel.HIGH,
) -> PredictionResult:
    snap = build_mock_snapshot()
    return PredictionResult(
        entity_id=entity_id,
        disruption_type=disruption_type,
        probability=probability,
        anomaly_score=anomaly_score,
        prediction_window_minutes=60,
        risk_level=risk_level,
        contributing_factors=["Phase 2 test prediction"],
        timestamp=snap.timestamp,
    )


def _assert_financial_identities(interventions: list[Intervention], baseline_loss: float) -> None:
    for item in interventions:
        assert item.estimated_total_cost == pytest.approx(
            item.intervention_cost + item.estimated_residual_loss, abs=0.02
        )
        assert item.estimated_savings == pytest.approx(
            baseline_loss - item.estimated_total_cost, abs=0.02
        )


def test_intervention_generation_all_categories_and_schema_compatibility():
    """Generate >= 3 schema-valid interventions for every disruption category."""
    snapshot = build_mock_snapshot()
    cases = [
        _pred("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.84, risk_level=RiskLevel.CRITICAL),
        _pred("M-B2", DisruptionType.MACHINE_FAILURE, probability=None, anomaly_score=-0.11, risk_level=RiskLevel.HIGH),
        _pred("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.HIGH),
        _pred("SHIFT-AFTERNOON", DisruptionType.WORKFORCE_SHORTAGE, risk_level=RiskLevel.MEDIUM),
        _pred("LINE-B", DisruptionType.QUALITY_DEVIATION, risk_level=RiskLevel.HIGH),
    ]

    for pred in cases:
        impact = calculate_business_impact(pred, snapshot)
        interventions = simulate_interventions(pred, impact, snapshot)
        assert len(interventions) >= 3
        assert all(isinstance(item, Intervention) for item in interventions)
        assert all(item.feasibility_reason.strip() for item in interventions)
        _assert_financial_identities(interventions, impact.estimated_financial_loss)
        # JSON serializable for frontend tables & LLM context
        payload = json.dumps([item.model_dump() for item in interventions])
        assert len(payload) > 0


def test_stable_intervention_ids_and_deterministic_ranking():
    """Verify intervention IDs and ranking order are identical across repeated calls."""
    snapshot = build_mock_snapshot()
    pred = _pred("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.84, risk_level=RiskLevel.CRITICAL)
    impact = calculate_business_impact(pred, snapshot)

    first = simulate_interventions(pred, impact, snapshot)
    second = simulate_interventions(pred, impact, snapshot)

    assert [i.intervention_id for i in first] == [i.intervention_id for i in second]
    assert first == second

    # Ranked: feasible items before infeasible items; ascending total_cost within feasible
    feasible_flags = [i.feasible for i in first]
    assert feasible_flags == sorted(feasible_flags, reverse=True)
    feasible_items = [i for i in first if i.feasible]
    assert [i.estimated_total_cost for i in feasible_items] == sorted(
        i.estimated_total_cost for i in feasible_items
    )
    assert first == rank_interventions(first)


def test_snapshot_is_not_mutated_during_simulation():
    """Confirm simulate_interventions preserves the input PlantSnapshot untouched."""
    snapshot = build_mock_snapshot()
    snapshot_before = snapshot.model_dump_json()

    for pred in [
        _pred("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.84, risk_level=RiskLevel.CRITICAL),
        _pred("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.HIGH),
        _pred("SHIFT-AFTERNOON", DisruptionType.WORKFORCE_SHORTAGE, risk_level=RiskLevel.HIGH),
        _pred("LINE-B", DisruptionType.QUALITY_DEVIATION, risk_level=RiskLevel.HIGH),
    ]:
        impact = calculate_business_impact(pred, snapshot)
        simulate_interventions(pred, impact, snapshot)

    assert snapshot.model_dump_json() == snapshot_before


def test_positive_and_negative_savings_not_clamped():
    """Verify negative savings occur and are never clamped to zero."""
    snapshot = build_mock_snapshot()
    # Anomaly on M-B2 has small baseline loss (~5,666.67 INR) vs inspection cost (6,500 INR)
    anom_pred = _pred("M-B2", DisruptionType.MACHINE_FAILURE, probability=None, anomaly_score=-0.11, risk_level=RiskLevel.HIGH)
    anom_impact = calculate_business_impact(anom_pred, snapshot)
    anom_interventions = simulate_interventions(anom_pred, anom_impact, snapshot)
    assert any(i.estimated_savings < 0.0 for i in anom_interventions)

    # Material shortage where replenishment arrives before stockout -> baseline=0.0 -> active mitigations have negative savings
    steel_pred = _pred("MAT-STEEL", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.MEDIUM)
    steel_impact = calculate_business_impact(steel_pred, snapshot)
    assert steel_impact.estimated_financial_loss == 0.0
    steel_interventions = simulate_interventions(steel_pred, steel_impact, snapshot)
    expedite = next(i for i in steel_interventions if i.intervention_id.endswith("EXPEDITE"))
    assert expedite.estimated_savings < 0.0

    # Positive savings on MAT-POLYMER expedite (saves ORD-103 penalty + downtime)
    poly_pred = _pred("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.HIGH)
    poly_impact = calculate_business_impact(poly_pred, snapshot)
    poly_interventions = simulate_interventions(poly_pred, poly_impact, snapshot)
    poly_best = select_best_intervention(poly_interventions)
    assert poly_best is not None
    assert poly_best.estimated_savings > 0.0


def test_insufficient_spare_capacity_blocks_machine_reallocation():
    """Reallocation must be marked infeasible when spare capacity or operational peers are absent."""
    snapshot = build_mock_snapshot()
    # Remove spare capacity on LINE-A (target == actual == 96.0)
    snapshot.production_lines[0] = snapshot.production_lines[0].model_copy(
        update={"target_units_per_hour": 96.0, "actual_units_per_hour": 96.0}
    )

    pred = _pred("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.84, risk_level=RiskLevel.CRITICAL)
    impact = calculate_business_impact(pred, snapshot)
    interventions = simulate_interventions(pred, impact, snapshot)
    realloc = next(i for i in interventions if i.intervention_id.endswith("REALLOCATE"))
    assert realloc.feasible is False
    assert "spare capacity" in realloc.feasibility_reason.lower()


def test_material_transfer_feasibility_and_insufficient_material():
    """Material transfer requires compatible surplus of the exact same material_id."""
    snapshot = build_mock_snapshot()
    pred = _pred("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.HIGH)
    impact = calculate_business_impact(pred, snapshot)

    # Default mock snapshot has no other line holding MAT-POLYMER
    interventions = simulate_interventions(pred, impact, snapshot)
    transfer = next(i for i in interventions if i.intervention_id.endswith("TRANSFER"))
    assert transfer.feasible is False
    assert "compatible surplus" in transfer.feasibility_reason.lower()

    # Add compatible MAT-POLYMER surplus on LINE-C (above minimum_stock_level)
    snapshot.inventory.append(
        InventoryStatus(
            material_id="MAT-POLYMER",
            production_line_id="LINE-C",
            available_quantity=650.0,
            hourly_consumption=50.0,
            replenishment_eta_hours=3.0,
            minimum_stock_level=200.0,
        )
    )
    impact_with_donor = calculate_business_impact(pred, snapshot)
    interventions_with_donor = simulate_interventions(pred, impact_with_donor, snapshot)
    transfer_feasible = next(
        i for i in interventions_with_donor if i.intervention_id.endswith("TRANSFER")
    )
    assert transfer_feasible.feasible is True
    assert "LINE-C" in transfer_feasible.feasibility_reason


def test_insufficient_workforce_availability_and_reallocation():
    """Workforce reallocation requires surplus staff; overtime respects pool cap."""
    snapshot = build_mock_snapshot()
    # Default snapshot has 0 surplus on MORNING (14/14) and NIGHT (10/10)
    pred = _pred("SHIFT-AFTERNOON", DisruptionType.WORKFORCE_SHORTAGE, risk_level=RiskLevel.MEDIUM)
    impact = calculate_business_impact(pred, snapshot)
    interventions = simulate_interventions(pred, impact, snapshot)

    realloc = next(i for i in interventions if i.intervention_id.endswith("REALLOCATE"))
    extra = next(i for i in interventions if i.intervention_id.endswith("EXTRA-STAFF"))
    assert realloc.feasible is False
    assert "surplus" in realloc.feasibility_reason.lower()
    assert extra.feasible is True  # deficit=2 <= max_overtime_workers_available=4

    # Now make deficit=6 (> cap 4) and add surplus=2 on SHIFT-MORNING
    snapshot.workforce[0] = WorkforceStatus(
        shift_id="SHIFT-MORNING",
        production_line_id="LINE-A",
        required_workers=12,
        available_workers=14,
    )
    snapshot.workforce[1] = WorkforceStatus(
        shift_id="SHIFT-AFTERNOON",
        production_line_id="LINE-B",
        required_workers=12,
        available_workers=6,
    )
    crit_pred = _pred("SHIFT-AFTERNOON", DisruptionType.WORKFORCE_SHORTAGE, risk_level=RiskLevel.CRITICAL)
    crit_impact = calculate_business_impact(crit_pred, snapshot)
    crit_interventions = simulate_interventions(crit_pred, crit_impact, snapshot)

    realloc2 = next(i for i in crit_interventions if i.intervention_id.endswith("REALLOCATE"))
    extra2 = next(i for i in crit_interventions if i.intervention_id.endswith("EXTRA-STAFF"))
    reduce_target = next(i for i in crit_interventions if i.intervention_id.endswith("REDUCE-TARGET"))
    assert realloc2.feasible is True
    assert extra2.feasible is False
    assert "exceeds" in extra2.feasibility_reason.lower()
    # CRITICAL risk cannot passively accept reduced target as feasible
    assert reduce_target.feasible is False


def test_critical_risk_no_action_and_no_feasible_interventions():
    """Verify critical no-action exclusion and graceful all-infeasible handling."""
    snapshot = build_mock_snapshot()
    # CRITICAL machine failure: no-action is retained for comparison but feasible=False
    crit_pred = _pred("M-A2", DisruptionType.MACHINE_FAILURE, probability=0.90, risk_level=RiskLevel.CRITICAL)
    crit_impact = calculate_business_impact(crit_pred, snapshot)
    crit_interventions = simulate_interventions(crit_pred, crit_impact, snapshot)
    no_action = next(i for i in crit_interventions if i.intervention_id.endswith("NO-ACTION"))
    assert no_action.feasible is False
    assert no_action.intervention_cost == 0.0
    assert no_action.estimated_savings == 0.0
    best = select_best_intervention(crit_interventions)
    assert best is not None
    assert best.intervention_id != no_action.intervention_id

    # Force zero feasible interventions: unknown/missing entity on CRITICAL risk
    missing_pred = _pred("M-UNKNOWN", DisruptionType.MACHINE_FAILURE, probability=0.90, risk_level=RiskLevel.CRITICAL)
    missing_impact = calculate_business_impact(missing_pred, snapshot)
    none_feasible = simulate_interventions(missing_pred, missing_impact, snapshot)
    assert len(none_feasible) == 4
    assert all(not i.feasible for i in none_feasible)
    assert select_best_intervention(none_feasible) is None


def test_ai_recommendation_context_compatibility_with_mocked_nvidia():
    """Verify simulated interventions align with AIRecommendation & mocked LLM integration."""
    snapshot = build_mock_snapshot()
    pred = _pred("MAT-POLYMER", DisruptionType.MATERIAL_SHORTAGE, risk_level=RiskLevel.HIGH)
    impact = calculate_business_impact(pred, snapshot)
    interventions = simulate_interventions(pred, impact, snapshot)

    best = select_best_intervention(interventions)
    assert best is not None
    feasible_ids = [i.intervention_id for i in interventions if i.feasible]
    assert best.intervention_id == feasible_ids[0]

    # Verify mocked generate_recommendation consumes our Intervention list cleanly
    mock_rec = AIRecommendation(
        summary=f"Expedite {pred.entity_id} replenishment to avoid ORD-103 penalty.",
        likely_root_causes=["Possible hypothesis: upstream supplier transit delay."],
        recommended_intervention_id=best.intervention_id,
        reasoning=(
            f"Selected {best.intervention_id} (total cost INR {best.estimated_total_cost:,.0f}, "
            f"savings INR {best.estimated_savings:,.0f})."
        ),
        urgency=pred.risk_level,
        suggested_department="Supply Chain & Inventory Control",
    )

    with patch("ai_engine.llm.generate_recommendation", return_value=mock_rec) as mocked_llm:
        from ai_engine import llm

        rec = llm.generate_recommendation(pred, impact, interventions)
        mocked_llm.assert_called_once_with(pred, impact, interventions)
        assert rec.recommended_intervention_id in feasible_ids
        assert rec.urgency == RiskLevel.HIGH
