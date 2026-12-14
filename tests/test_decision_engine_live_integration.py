"""Live end-to-end integration and edge-case tests for the Decision Engine.

Verifies:
- Shared dependency graph reuse in ``evaluate_disruptions`` (single build per batch).
- Time-to-disruption (``prediction_window_minutes``) ordering in ``prioritize_alerts``.
- Overlap-adjusted portfolio exposure (``calculate_portfolio_exposure_inr``) avoiding
  blind double-counting on shared production lines.
- Complete FastAPI live-mode (``USE_MOCK_DATA=false``) execution across all four
  scenario types (``machine_degradation``, ``material_shortage``,
  ``workforce_shortage``, ``quality_deviation``), namespaced dependency path lookup,
  what-if simulation, deterministic/LLM recommendation, and strict HITL approval.
- Explicit ``HUMAN_REVIEW_REQUIRED`` blocking when no feasible intervention exists.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.database import get_session, init_db
from backend.main import create_app
from backend.models.database_models import upsert_alert_records
from backend.services.orchestrator import build_mock_snapshot
from data_engine.simulator import reset_simulation
from decision_engine.dependency_graph import build_dependency_graph as _real_build_graph
from decision_engine.impact import (
    calculate_business_impact,
    calculate_portfolio_exposure_inr,
)
from decision_engine.pipeline import evaluate_disruptions
from decision_engine.risk import prioritize_alerts
from shared.enums import AlertStatus, DisruptionType, RiskLevel
from shared.schemas import (
    BusinessImpact,
    DisruptionAlert,
    Intervention,
    PredictionResult,
)


def _alert(
    alert_id: str,
    entity_id: str,
    risk_level: RiskLevel,
    *,
    estimated_loss: float,
    expected_loss: float | None = None,
    lines: list[str] | None = None,
    window_minutes: int = 60,
) -> DisruptionAlert:
    now = datetime(2026, 12, 14, 7, 30, 0, tzinfo=timezone.utc)
    return DisruptionAlert(
        alert_id=alert_id,
        prediction=PredictionResult(
            entity_id=entity_id,
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.8 if expected_loss is not None else None,
            anomaly_score=None,
            prediction_window_minutes=window_minutes,
            risk_level=risk_level,
            contributing_factors=["Test"],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=lines if lines is not None else ["LINE-A"],
            affected_customer_orders=["ORD-101"],
            estimated_downtime_hours=1.5,
            estimated_units_lost=100.0,
            estimated_financial_loss=estimated_loss,
            expected_financial_loss=expected_loss,
        ),
        interventions=[
            Intervention(
                intervention_id=f"INT-{alert_id}",
                title="Test Action",
                description="Action description",
                intervention_cost=4000.0,
                estimated_residual_loss=max(0.0, estimated_loss - 20000.0),
                estimated_total_cost=max(0.0, estimated_loss - 16000.0),
                estimated_savings=16000.0,
                estimated_delay_minutes=20,
                feasible=True,
                feasibility_reason="Feasible for test.",
            )
        ],
        recommendation=None,
        status=AlertStatus.OPEN,
        created_at=now,
    )


def test_evaluate_disruptions_reuses_single_dependency_graph():
    """Verify batch evaluation builds the snapshot dependency graph once instead of per prediction."""
    snapshot = build_mock_snapshot()
    t0 = snapshot.timestamp
    predictions = [
        PredictionResult(
            entity_id="M-A2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.84,
            anomaly_score=-0.14,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=["Degraded bearing"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="M-B2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=None,
            anomaly_score=-0.11,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["IF outlier"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="LINE-B",
            disruption_type=DisruptionType.QUALITY_DEVIATION,
            probability=None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Defect rate spike"],
            timestamp=t0,
        ),
    ]

    with patch(
        "decision_engine.pipeline.build_dependency_graph",
        wraps=_real_build_graph,
    ) as spy_graph:
        alerts = evaluate_disruptions(predictions, snapshot, created_at=t0)

    assert len(alerts) == 3
    assert spy_graph.call_count == 1


def test_prioritize_alerts_considers_time_to_disruption():
    """Earlier prediction windows rank ahead when severity and financial exposure tie."""
    later = _alert(
        "A-60M",
        "M-A1",
        RiskLevel.HIGH,
        estimated_loss=100000.0,
        window_minutes=60,
    )
    sooner = _alert(
        "A-15M",
        "M-A2",
        RiskLevel.HIGH,
        estimated_loss=100000.0,
        window_minutes=15,
    )
    ranked = prioritize_alerts([later, sooner])
    assert [a.alert_id for a in ranked] == ["A-15M", "A-60M"]


def test_overlap_adjusted_portfolio_exposure_avoids_double_counting():
    """Shared-line alerts do not inflate portfolio exposure beyond line coverage."""
    assert calculate_portfolio_exposure_inr([]) == 0.0

    line_a_machine = _alert(
        "A-LINEA-1", "M-A2", RiskLevel.CRITICAL, estimated_loss=100000.0, lines=["LINE-A"]
    )
    line_a_quality = _alert(
        "A-LINEA-2", "LINE-A", RiskLevel.HIGH, estimated_loss=30000.0, lines=["LINE-A"]
    )
    line_b_material = _alert(
        "A-LINEB-1", "MAT-POLYMER", RiskLevel.HIGH, estimated_loss=200000.0, lines=["LINE-B"]
    )
    multi_line_shift = _alert(
        "A-MULTI",
        "SHIFT-NIGHT",
        RiskLevel.HIGH,
        estimated_loss=240000.0,
        lines=["LINE-A", "LINE-B"],
    )

    # Overlapping on LINE-A takes max (100k, not 130k); disjoint LINE-B adds 200k -> 300k
    exposure_two_lines = calculate_portfolio_exposure_inr(
        [line_a_machine, line_a_quality, line_b_material]
    )
    assert exposure_two_lines == pytest.approx(300000.0, abs=0.02)

    # Adding a multi-line shift (240k across LINE-A & LINE-B) below covered 300k adds 0
    exposure_with_shift = calculate_portfolio_exposure_inr(
        [line_a_machine, line_a_quality, line_b_material, multi_line_shift]
    )
    assert exposure_with_shift == pytest.approx(300000.0, abs=0.02)


@pytest.mark.parametrize(
    ("scenario_type", "entity_id", "expected_line", "expected_disruption"),
    [
        ("machine_degradation", "M-A1", "LINE-A", "machine_failure"),
        ("material_shortage", "MAT-POLYMER", "LINE-B", "material_shortage"),
        ("workforce_shortage", "SHIFT-AFTERNOON", "LINE-B", "workforce_shortage"),
        ("quality_deviation", "LINE-A", "LINE-A", "quality_deviation"),
    ],
)
def test_live_mode_all_scenarios_e2e_and_explicit_approval(
    tmp_path,
    monkeypatch,
    scenario_type: str,
    entity_id: str,
    expected_line: str,
    expected_disruption: str,
):
    """Run Data -> AI -> Decision -> Recommend -> HITL Approve for every scenario in live mode."""
    db_file = tmp_path / f"live_{scenario_type}.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    reset_simulation()

    try:
        app = create_app()
        with TestClient(app) as client:
            scen_res = client.post(
                "/api/scenario",
                json={
                    "scenario_type": scenario_type,
                    "entity_id": entity_id,
                    "severity": 0.9,
                },
            )
            assert scen_res.status_code == 200
            scen_data = scen_res.json()
            assert scen_data["is_mock"] is False
            assert scen_data["data_source"] == "live_pipeline"

            target_alert = next(
                a
                for a in scen_data["generated_alerts"]
                if a["prediction"]["entity_id"] == entity_id
                and a["prediction"]["disruption_type"] == expected_disruption
            )
            assert target_alert["status"] == "open"
            assert expected_line in target_alert["business_impact"]["affected_production_lines"]
            assert len(target_alert["interventions"]) == 4

            impact_res = client.get(f"/api/alerts/{target_alert['alert_id']}/impact")
            assert impact_res.status_code == 200
            impact_body = impact_res.json()
            assert impact_body["data_source"] == "decision_engine"
            assert impact_body["dependency_path"][0] == entity_id
            assert expected_line in impact_body["dependency_path"]

            sim_res = client.post(
                "/api/simulate", json={"alert_id": target_alert["alert_id"]}
            )
            assert sim_res.status_code == 200
            sim_body = sim_res.json()
            assert sim_body["data_source"] == "decision_engine"
            best_id = sim_body["best_intervention_id"]
            assert best_id is not None

            rec_res = client.post(
                "/api/recommend", json={"alert_id": target_alert["alert_id"]}
            )
            assert rec_res.status_code == 200
            rec_body = rec_res.json()
            assert rec_body["is_mock"] is False
            assert rec_body["recommendation"]["recommended_intervention_id"] == best_id

            approve_res = client.post(
                f"/api/alerts/{target_alert['alert_id']}/approve",
                json={"intervention_id": best_id, "approved_by": "Shift Lead"},
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["new_status"] == "approved"
            assert approve_res.json()["simulated_only"] is True
    finally:
        reset_simulation()
        get_settings.cache_clear()


def test_live_mode_no_feasible_interventions_blocks_approval(tmp_path, monkeypatch):
    """Alerts with zero feasible interventions trigger HUMAN_REVIEW_REQUIRED and block approval."""
    db_file = tmp_path / "human_review.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    reset_simulation()

    try:
        snapshot = build_mock_snapshot()
        missing_pred = PredictionResult(
            entity_id="UNKNOWN-ENTITY",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.85,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=["Missing telemetry test"],
            timestamp=snapshot.timestamp,
        )
        alerts = evaluate_disruptions([missing_pred], snapshot, created_at=snapshot.timestamp)
        assert len(alerts) == 1
        assert all(not i.feasible for i in alerts[0].interventions)
        impact = calculate_business_impact(missing_pred, snapshot)
        assert impact.estimated_financial_loss == 0.0

        init_db(str(db_file))
        with get_session(str(db_file)) as session:
            upsert_alert_records(session, alerts)

        app = create_app()
        with TestClient(app) as client:
            rec_res = client.post(
                "/api/recommend", json={"alert_id": alerts[0].alert_id}
            )
            assert rec_res.status_code == 200
            assert (
                rec_res.json()["recommendation"]["recommended_intervention_id"]
                == "HUMAN_REVIEW_REQUIRED"
            )

            app_res = client.post(
                f"/api/alerts/{alerts[0].alert_id}/approve",
                json={
                    "intervention_id": "HUMAN_REVIEW_REQUIRED",
                    "approved_by": "Shift Lead",
                },
            )
            assert app_res.status_code == 422
    finally:
        reset_simulation()
        get_settings.cache_clear()


def test_scenario_decoupled_from_llm_polling_and_idempotent(tmp_path, monkeypatch):
    """Verify /scenario, /dashboard, and /alerts never block on NVIDIA and handle duplicate request_ids."""
    import sqlite3
    import time

    db_file = tmp_path / "decoupled.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-key-present")
    get_settings.cache_clear()
    reset_simulation()

    llm_calls: list[str] = []

    def _mock_generate_rec(prediction, impact, interventions, allow_mock=None):
        from ai_engine.llm import build_deterministic_fallback

        llm_calls.append(prediction.entity_id)
        rec = build_deterministic_fallback(
            prediction, impact, interventions, reason="mocked_async_rec"
        )
        return rec, False, "ai_engine_llm"

    try:
        with patch(
            "backend.services.integration_service.ai_service.generate_recommendation",
            side_effect=_mock_generate_rec,
        ):
            app = create_app()
            with TestClient(app) as client:
                # 1. Dashboard & alerts polling never triggers NVIDIA recommendations
                assert client.get("/api/dashboard").status_code == 200
                assert client.get("/api/alerts").status_code == 200
                assert client.get("/api/dashboard").status_code == 200
                assert llm_calls == []

                # 2. Scenario injection executes fast without invoking NVIDIA LLM
                t0 = time.perf_counter()
                scen1 = client.post(
                    "/api/scenario",
                    json={
                        "scenario_type": "machine_degradation",
                        "entity_id": "M-A1",
                        "severity": 0.9,
                        "request_id": "req-timeout-retry-001",
                    },
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                assert scen1.status_code == 200
                assert elapsed_ms < 3000.0
                assert llm_calls == []

                body1 = scen1.json()
                target1 = next(
                    a
                    for a in body1["generated_alerts"]
                    if a["prediction"]["entity_id"] == "M-A1"
                )
                assert target1["status"] == "open"
                assert len(target1["interventions"]) == 4
                assert target1["business_impact"]["estimated_financial_loss"] > 0

                # 3. Duplicate submission with same request_id returns cached response cleanly
                scen2 = client.post(
                    "/api/scenario",
                    json={
                        "scenario_type": "machine_degradation",
                        "entity_id": "M-A1",
                        "severity": 0.9,
                        "request_id": "req-timeout-retry-001",
                    },
                )
                assert scen2.status_code == 200
                assert scen2.json()["generated_alerts"][0]["alert_id"] == body1["generated_alerts"][0]["alert_id"]
                with sqlite3.connect(db_file) as conn:
                    count = conn.execute("SELECT COUNT(*) FROM scenario_events").fetchone()[0]
                assert count == 1

                # 4. Separate /api/recommend generates recommendation once and polling preserves it without re-calling LLM
                rec_res = client.post(
                    "/api/recommend", json={"alert_id": target1["alert_id"]}
                )
                assert rec_res.status_code == 200
                assert len(llm_calls) == 1

                dash_after = client.get("/api/dashboard")
                assert dash_after.status_code == 200
                hydrated = next(
                    a
                    for a in dash_after.json()["top_alerts"]
                    if a["alert_id"] == target1["alert_id"]
                )
                assert hydrated["recommendation"] is not None
                assert hydrated["status"] == "open"
                assert len(llm_calls) == 1
    finally:
        reset_simulation()
        get_settings.cache_clear()
