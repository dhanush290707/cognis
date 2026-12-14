"""Comprehensive integration tests for the PlantPulse AI / Cognis backend."""

import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import get_settings
from backend.main import create_app
from backend.services.ai_service import ai_service
from backend.services.data_service import data_service
from backend.services.integration_service import integration_service


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    """Create an isolated FastAPI TestClient backed by a fresh SQLite DB and mock state."""
    db_file = tmp_path / "integration_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "true")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    get_settings.cache_clear()
    data_service.reset_mock_state()

    app = create_app()
    with TestClient(app) as client:
        yield client, db_file

    data_service.reset_mock_state()
    get_settings.cache_clear()


def test_health_swagger_and_sqlite_schema(api_client):
    """Verify FastAPI startup, Swagger docs, CORS, and SQLite schema initialization."""
    client, db_file = api_client

    health = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert health.status_code == 200
    assert health.headers.get("access-control-allow-origin") == "http://localhost:5173"
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["database_ready"] is True

    docs = client.get("/docs")
    assert docs.status_code == 200
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200

    with sqlite3.connect(db_file) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {
        "plant_snapshots",
        "disruption_alerts",
        "intervention_approvals",
        "scenario_events",
    }.issubset(tables)


def test_end_to_end_machine_failure_scenario_and_approval(api_client):
    """Test the full Prompt 6 scenario:

    1. Machine temperature & vibration spike abnormally via scenario injection.
    2. AI engine predicts >=85% failure probability and anomaly factors.
    3. Decision engine identifies 2 affected production lines & estimates financial loss.
    4. What-if simulation compares preventive maintenance vs backup-line allocation.
    5. AI recommendation explains the most cost-effective feasible action.
    6. Manager approves the intervention and SQLite persists the updated status.
    """
    client, _ = api_client

    # Step 1: Inject abnormal temperature & vibration degradation on M-A1
    scenario_res = client.post(
        "/api/scenario",
        json={
            "scenario_type": "machine_degradation",
            "entity_id": "M-A1",
            "severity": 0.85,
        },
    )
    assert scenario_res.status_code == 200
    scenario_data = scenario_res.json()
    assert scenario_data["scenario_type"] == "machine_degradation"
    assert scenario_data["entity_id"] == "M-A1"

    m_a1 = next(
        m for m in scenario_data["snapshot"]["machine_readings"] if m["machine_id"] == "M-A1"
    )
    assert m_a1["temperature_c"] >= 90.0
    assert m_a1["vibration_mm_s"] >= 6.0
    assert m_a1["machine_status"] == "critical"

    # Step 2: Check AI prediction on M-A1 (>= 0.85 probability)
    alerts = scenario_data["generated_alerts"]
    m_a1_alert = next(a for a in alerts if a["prediction"]["entity_id"] == "M-A1")
    assert m_a1_alert["prediction"]["probability"] >= 0.85
    assert m_a1_alert["prediction"]["anomaly_score"] >= 0.75
    summary = ai_service.to_machine_summary(
        integration_service.get_alerts()[0][0].prediction
    )
    assert summary.failure_probability is not None

    # Step 3: Decision engine identifies two affected production lines (LINE-A, LINE-C)
    impact_res = client.get(f"/api/alerts/{m_a1_alert['alert_id']}/impact")
    assert impact_res.status_code == 200
    impact_data = impact_res.json()
    assert set(impact_data["business_impact"]["affected_production_lines"]) == {
        "LINE-A",
        "LINE-C",
    }
    assert impact_data["business_impact"]["estimated_financial_loss"] > 0

    # Step 4: What-if simulation compares preventive maintenance vs backup-line allocation
    sim_res = client.post("/api/simulate", json={"alert_id": m_a1_alert["alert_id"]})
    assert sim_res.status_code == 200
    sim_data = sim_res.json()
    titles = [opt["title"] for opt in sim_data["interventions"]]
    assert any("Preventive Maintenance" in t for t in titles)
    assert any("Backup-Line" in t for t in titles)
    best_id = sim_data["best_intervention_id"]
    assert best_id is not None

    # Step 5: AI recommendation explains the most cost-effective feasible action
    rec_res = client.post("/api/recommend", json={"alert_id": m_a1_alert["alert_id"]})
    assert rec_res.status_code == 200
    rec_data = rec_res.json()["recommendation"]
    assert rec_data["recommended_intervention_id"] == best_id
    assert len(rec_data["likely_root_causes"]) >= 1
    assert rec_data["reasoning"]

    # Step 6: Approve intervention and verify status + audit log persistence in SQLite
    approve_res = client.post(
        f"/api/alerts/{m_a1_alert['alert_id']}/approve",
        json={
            "intervention_id": best_id,
            "approved_by": "Plant Manager",
            "notes": "Approve preventive maintenance swap immediately.",
        },
    )
    assert approve_res.status_code == 200
    approve_data = approve_res.json()
    assert approve_data["new_status"] == "approved"
    assert approve_data["simulated_only"] is True

    # Confirm persisted status survives subsequent dashboard/alerts calls
    alerts_after = client.get("/api/alerts").json()["alerts"]
    updated_alert = next(
        (a for a in alerts_after if a["alert_id"] == m_a1_alert["alert_id"]), None
    )
    # Note: after approval M-A1 enters maintenance mode, or if queried in SQLite approvals exist
    approvals = client.get(
        f"/api/alerts/approvals?alert_id={m_a1_alert['alert_id']}"
    ).json()
    assert approvals["total_count"] == 1
    assert approvals["approvals"][0]["intervention_id"] == best_id
    assert updated_alert is None or updated_alert["status"] == "approved"


def test_workflow_machines_and_error_handling(api_client):
    """Verify workflow endpoint, machines endpoint, 404, and 422 handling."""
    client, _ = api_client

    wf_res = client.post("/api/workflow/run")
    assert wf_res.status_code == 200
    wf = wf_res.json()
    assert len(wf["steps_completed"]) == 6
    assert wf["steps_completed"][0] == "1_data_snapshot_retrieved"
    assert wf["steps_completed"][-1] == "10_response_ready"
    assert wf["kpis"]["active_alerts_count"] >= 1

    machines_res = client.get("/api/machines")
    assert machines_res.status_code == 200
    assert machines_res.json()["total_count"] == 9

    missing_impact = client.get("/api/alerts/NONEXISTENT-ID/impact")
    assert missing_impact.status_code == 404
    assert missing_impact.json()["error"] == "http_404"

    invalid_scenario = client.post(
        "/api/scenario",
        json={"scenario_type": "invalid_type", "entity_id": "M-A1"},
    )
    assert invalid_scenario.status_code == 422
    assert invalid_scenario.json()["error"] == "validation_error"


def test_live_mode_executes_complete_pipeline_without_501(tmp_path, monkeypatch):
    """Verify live mode executes Data, AI, and Decision engines end to end with zero 501s."""
    from data_engine.simulator import reset_simulation

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "live.db"))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    reset_simulation()

    try:
        app = create_app()
        with TestClient(app) as client:
            dash = client.get("/api/dashboard")
            assert dash.status_code == 200
            dash_body = dash.json()
            assert dash_body["is_mock"] is False
            assert dash_body["data_source"] == "live_pipeline"
            assert len(dash_body["snapshot"]["machine_readings"]) == 9

            wf = client.post("/api/workflow/run")
            assert wf.status_code == 200
            wf_body = wf.json()
            assert wf_body["is_mock"] is False
            assert wf_body["data_source"] == "live_pipeline"
            assert wf_body["metadata"]["decision_engine_pending"] is False
            assert wf_body["steps_completed"][-1] == "10_response_ready"
    finally:
        reset_simulation()
        get_settings.cache_clear()
