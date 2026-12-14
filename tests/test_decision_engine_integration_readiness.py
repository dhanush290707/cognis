"""Integration-readiness compatibility tests for Decision Engine.

Verifies real package exports, schema round-trips with backend API response
models, and cleanly reports blocked cross-module live tests when peer engines
are still baseline stubs on this branch.
"""

from __future__ import annotations

import pytest

from ai_engine.llm import generate_recommendation
from ai_engine.pipeline import run_ai_pipeline
from backend.services.orchestrator import build_mock_snapshot, build_mock_kpis
from data_engine.simulator import get_plant_snapshot
from decision_engine import (
    build_dependency_graph,
    calculate_business_impact,
    evaluate_disruptions,
    prioritize_alerts,
    simulate_interventions,
)
from decision_engine.dependency_graph import get_dependency_path
from decision_engine.pipeline import select_alert_recommended_intervention
from shared.enums import DisruptionType, RiskLevel
from shared.schemas import (
    AlertImpactResponse,
    AlertsResponse,
    PredictionResult,
    SimulateResponse,
)


def test_decision_engine_package_exports_and_api_response_contracts():
    """Verify real Decision Engine outputs serialize cleanly into shared API response schemas."""
    snapshot = build_mock_snapshot()
    graph = build_dependency_graph(snapshot)

    preds = [
        PredictionResult(
            entity_id="M-A2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.84,
            anomaly_score=-0.12,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=["Compatibility contract check"],
            timestamp=snapshot.timestamp,
        ),
        PredictionResult(
            entity_id="MAT-POLYMER",
            disruption_type=DisruptionType.MATERIAL_SHORTAGE,
            probability=None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Compatibility contract check"],
            timestamp=snapshot.timestamp,
        ),
    ]

    alerts = evaluate_disruptions(preds, snapshot, created_at=snapshot.timestamp)
    assert len(alerts) == 2
    assert prioritize_alerts(alerts) == alerts

    # Verify AlertsResponse, AlertImpactResponse, SimulateResponse, and DashboardKPIs
    alerts_response = AlertsResponse(
        is_mock=True,
        data_source="decision_engine_contract_test",
        alerts=alerts,
        total_count=len(alerts),
    )
    assert alerts_response.total_count == 2

    first = alerts[0]
    dep_path = get_dependency_path(
        graph,
        first.prediction.entity_id,
        disruption_type=first.prediction.disruption_type,
        active_orders_only=True,
    )
    impact_response = AlertImpactResponse(
        is_mock=True,
        data_source="decision_engine_contract_test",
        alert_id=first.alert_id,
        business_impact=calculate_business_impact(first.prediction, snapshot),
        dependency_path=dep_path,
    )
    assert impact_response.dependency_path[0] == first.prediction.entity_id

    best = select_alert_recommended_intervention(first)
    sim_interventions = simulate_interventions(
        first.prediction, first.business_impact, snapshot
    )
    simulate_response = SimulateResponse(
        is_mock=True,
        data_source="decision_engine_contract_test",
        alert_id=first.alert_id,
        baseline_expected_loss_inr=(
            first.business_impact.expected_financial_loss
            if first.business_impact.expected_financial_loss is not None
            else first.business_impact.estimated_financial_loss
        ),
        interventions=sim_interventions,
        best_intervention_id=best.intervention_id if best is not None else None,
    )
    assert simulate_response.best_intervention_id is not None

    kpis = build_mock_kpis(snapshot, alerts)
    assert kpis.active_alerts_count == 2


def test_live_cross_module_data_ai_decision_llm_integration():
    """Execute live Data -> AI -> Decision -> LLM chain when peer modules are merged."""
    try:
        snapshot = get_plant_snapshot()
    except NotImplementedError as exc:
        pytest.skip(f"Blocked on unmerged Data Engine stub: {exc}")

    try:
        predictions = run_ai_pipeline(snapshot)
    except NotImplementedError as exc:
        pytest.skip(f"Blocked on unmerged AI Engine stub: {exc}")

    alerts = evaluate_disruptions(predictions, snapshot)
    assert isinstance(alerts, list)

    if alerts:
        top = alerts[0]
        try:
            rec = generate_recommendation(
                top.prediction, top.business_impact, top.interventions
            )
            assert rec.recommended_intervention_id
        except NotImplementedError as exc:
            pytest.skip(f"Blocked on unmerged AI LLM stub: {exc}")
