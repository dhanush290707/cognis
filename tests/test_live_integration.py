"""Regression tests for Data Engine import safety and live-mode end-to-end integration."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ai_engine.pipeline import run_pipeline_with_diagnostics
from backend.config import get_settings
from backend.main import create_app
from data_engine import config as data_config
from data_engine.repository import OperationalRepository
from data_engine.simulator import (
    get_plant_snapshot,
    inject_scenario,
    reset_simulation,
    step_simulation,
)
from shared.enums import DisruptionType, RiskLevel, ScenarioType


def test_missing_ai4i_dataset_does_not_fail_at_import(tmp_path):
    """Ensure data_engine config & modules import cleanly when optional AI4I CSV is absent."""
    assert hasattr(data_config, "get_ai4i_csv")
    empty_raw = tmp_path / "empty_raw"
    empty_raw.mkdir(parents=True, exist_ok=True)
    with pytest.raises(FileNotFoundError, match="ai4i2020.csv"):
        data_config.get_ai4i_csv(raw_dir=empty_raw)


def test_data_engine_to_ai_engine_live_scenarios():
    """Verify Data Engine snapshots, step advancement, and scenarios produce live AI detections."""
    repo = OperationalRepository()
    try:
        reset_simulation()
        baseline_snap = get_plant_snapshot()
        assert len(baseline_snap.machine_readings) == 9
        assert len(baseline_snap.production_lines) == 3
        assert len(baseline_snap.inventory) == 3
        assert len(baseline_snap.workforce) == 9

        # Advance one simulation step and confirm timestamp advances
        stepped = step_simulation(1)
        assert stepped.timestamp > baseline_snap.timestamp

        # 1. Machine degradation scenario -> detected by RF & IF
        reset_simulation()
        mach_snap = inject_scenario(ScenarioType.MACHINE_DEGRADATION, "M-A1", severity=0.85)
        mach_res = run_pipeline_with_diagnostics(
            mach_snap,
            historical_readings=repo.get_machine_history(),
            historical_quality=repo.get_quality_history(),
        )
        m_a1_pred = next(
            (p for p in mach_res.predictions if p.entity_id == "M-A1"),
            None,
        )
        assert m_a1_pred is not None
        assert m_a1_pred.disruption_type == DisruptionType.MACHINE_FAILURE
        assert m_a1_pred.probability is not None and m_a1_pred.probability >= 0.35
        assert m_a1_pred.anomaly_score is not None and m_a1_pred.anomaly_score < 0.0
        assert m_a1_pred.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)

        # 2. Material shortage scenario -> deterministic shortage risk
        reset_simulation()
        mat_snap = inject_scenario(ScenarioType.MATERIAL_SHORTAGE, "MAT-STEEL", severity=0.85)
        mat_res = run_pipeline_with_diagnostics(
            mat_snap,
            historical_readings=repo.get_machine_history(),
            historical_quality=repo.get_quality_history(),
        )
        assert any(
            p.entity_id == "MAT-STEEL" and p.disruption_type == DisruptionType.MATERIAL_SHORTAGE
            for p in mat_res.predictions
        )

        # 3. Workforce shortage scenario -> deterministic workforce deficit risk
        reset_simulation()
        wf_snap = inject_scenario(ScenarioType.WORKFORCE_SHORTAGE, "SHIFT-MORNING", severity=0.85)
        wf_res = run_pipeline_with_diagnostics(
            wf_snap,
            historical_readings=repo.get_machine_history(),
            historical_quality=repo.get_quality_history(),
        )
        assert any(
            p.entity_id == "SHIFT-MORNING" and p.disruption_type == DisruptionType.WORKFORCE_SHORTAGE
            for p in wf_res.predictions
        )

        # 4. Quality deviation scenario -> escalated defect rate detected
        reset_simulation()
        qual_snap = inject_scenario(ScenarioType.QUALITY_DEVIATION, "LINE-A", severity=0.85)
        qual_res = run_pipeline_with_diagnostics(
            qual_snap,
            historical_readings=repo.get_machine_history(),
            historical_quality=repo.get_quality_history(),
        )
        line_a_qual = next(
            p
            for p in qual_res.predictions
            if p.entity_id == "LINE-A" and p.disruption_type == DisruptionType.QUALITY_DEVIATION
        )
        assert line_a_qual.probability is None
        assert line_a_qual.risk_level == RiskLevel.CRITICAL
    finally:
        reset_simulation()


def test_backend_live_mode_end_to_end_routes(tmp_path, monkeypatch):
    """Verify USE_MOCK_DATA=false serves complete Data, AI, Decision, and HITL routes."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "live_routes.db"))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("CORS_ORIGINS", "http://127.0.0.1:5173")
    get_settings.cache_clear()
    reset_simulation()

    app = create_app()
    try:
        with TestClient(app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["use_mock_data"] is False

            machines = client.get("/api/machines")
            assert machines.status_code == 200
            assert machines.json()["is_mock"] is False
            assert machines.json()["data_source"] == "data_engine"
            assert machines.json()["total_count"] == 9

            dashboard = client.get("/api/dashboard")
            assert dashboard.status_code == 200
            dash_data = dashboard.json()
            assert dash_data["is_mock"] is False
            assert dash_data["data_source"] == "live_pipeline"
            assert len(dash_data["snapshot"]["production_lines"]) == 3

            scenario = client.post(
                "/api/scenario",
                json={
                    "scenario_type": "machine_degradation",
                    "entity_id": "M-A1",
                    "severity": 0.85,
                },
            )
            assert scenario.status_code == 200
            scen_data = scenario.json()
            assert scen_data["is_mock"] is False
            assert scen_data["data_source"] == "live_pipeline"
            alerts = scen_data["generated_alerts"]
            m_a1_alert = next(
                a for a in alerts if a["prediction"]["entity_id"] == "M-A1"
            )
            assert m_a1_alert["status"] == "open"
            assert m_a1_alert["prediction"]["probability"] >= 0.35
            assert len(m_a1_alert["interventions"]) >= 3
            assert m_a1_alert["business_impact"]["estimated_financial_loss"] > 0
            assert m_a1_alert["business_impact"]["expected_financial_loss"] is not None

            alerts_res = client.get("/api/alerts")
            assert alerts_res.status_code == 200
            assert alerts_res.json()["is_mock"] is False
            assert alerts_res.json()["data_source"] == "live_pipeline"

            # Complete Decision Engine routes must execute cleanly (HTTP 200, never 501)
            impact_res = client.get(f"/api/alerts/{m_a1_alert['alert_id']}/impact")
            assert impact_res.status_code == 200
            impact_data = impact_res.json()
            assert impact_data["is_mock"] is False
            assert impact_data["data_source"] == "decision_engine"
            assert impact_data["dependency_path"][0] == "M-A1"
            assert "LINE-A" in impact_data["dependency_path"]

            sim_res = client.post("/api/simulate", json={"alert_id": m_a1_alert["alert_id"]})
            assert sim_res.status_code == 200
            sim_data = sim_res.json()
            assert sim_data["is_mock"] is False
            assert sim_data["data_source"] == "decision_engine"
            assert sim_data["best_intervention_id"] is not None

            rec_res = client.post("/api/recommend", json={"alert_id": m_a1_alert["alert_id"]})
            assert rec_res.status_code == 200
            rec_data = rec_res.json()
            assert rec_data["is_mock"] is False
            assert rec_data["data_source"] == "deterministic_fallback"
            assert rec_data["recommendation"]["recommended_intervention_id"] == sim_data["best_intervention_id"]

            approve_res = client.post(
                f"/api/alerts/{m_a1_alert['alert_id']}/approve",
                json={
                    "intervention_id": sim_data["best_intervention_id"],
                    "approved_by": "Integration QA",
                },
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["simulated_only"] is True
            assert approve_res.json()["new_status"] == "approved"
    finally:
        reset_simulation()
        get_settings.cache_clear()
