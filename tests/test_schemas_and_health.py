"""Smoke tests for shared schemas, module guards, and FastAPI health/mock endpoints."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from ai_engine.model_loader import ModelArtifactMissingError
from ai_engine.predict import predict_disruptions
from backend.config import get_settings
from backend.main import create_app
from backend.services.data_service import data_service
from backend.services.orchestrator import analyze_plant, build_mock_snapshot
from decision_engine.impact import calculate_business_impact
from shared.enums import DisruptionType, RiskLevel
from shared.schemas import BusinessImpact, PredictionResult


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Create a FastAPI TestClient backed by an isolated temporary SQLite file."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test_cognis.db"))
    monkeypatch.setenv("USE_MOCK_DATA", "true")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    data_service.reset_mock_state()

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    data_service.reset_mock_state()
    get_settings.cache_clear()


def test_prediction_and_impact_schema_validation():
    """Verify PredictionResult and BusinessImpact constraints and nullable fields."""
    now = datetime.now(timezone.utc)

    nullable_pred = PredictionResult(
        entity_id="M-A1",
        disruption_type=DisruptionType.MACHINE_FAILURE,
        probability=None,
        anomaly_score=None,
        prediction_window_minutes=60,
        risk_level=RiskLevel.MEDIUM,
        contributing_factors=["Model unavailable"],
        timestamp=now,
    )
    assert nullable_pred.probability is None
    assert nullable_pred.anomaly_score is None

    impact = BusinessImpact(
        affected_production_lines=["LINE-A"],
        affected_customer_orders=["ORD-101"],
        estimated_downtime_hours=2.0,
        estimated_units_lost=200.0,
        estimated_financial_loss=170000.0,
        expected_financial_loss=None,
    )
    assert impact.expected_financial_loss is None

    with pytest.raises(ValidationError):
        PredictionResult(
            entity_id="M-A1",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=1.25,
            anomaly_score=0.5,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=[],
            timestamp=now,
        )


def test_mock_snapshot_topology():
    """Verify scaffold snapshot represents 3 lines, 9 machines, 3 materials, 3 shifts, 5 orders."""
    snapshot = build_mock_snapshot()
    assert len(snapshot.production_lines) == 3
    assert len(snapshot.machine_readings) == 9
    assert len(snapshot.inventory) == 3
    assert len(snapshot.workforce) == 3
    assert len(snapshot.quality) == 3
    assert len(snapshot.customer_orders) == 5


def test_health_endpoint(client: TestClient):
    """Verify GET /api/health succeeds without an NVIDIA API key."""
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Cognis"
    assert payload["use_mock_data"] is True
    assert payload["nvidia_configured"] is False
    assert payload["database_ready"] is True


def test_mock_endpoints_smoke(client: TestClient):
    """Verify all scaffold endpoints return valid schema-conforming labelled mock payloads."""
    dashboard_res = client.get("/api/dashboard")
    assert dashboard_res.status_code == 200
    assert dashboard_res.json()["is_mock"] is True

    machines_res = client.get("/api/machines")
    assert machines_res.status_code == 200
    assert machines_res.json()["total_count"] == 9

    alerts_res = client.get("/api/alerts")
    assert alerts_res.status_code == 200
    alerts = alerts_res.json()["alerts"]
    assert len(alerts) >= 1
    first_alert_id = alerts[0]["alert_id"]

    impact_res = client.get(f"/api/alerts/{first_alert_id}/impact")
    assert impact_res.status_code == 200
    assert impact_res.json()["alert_id"] == first_alert_id

    scenario_res = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A2", "severity": 0.85},
    )
    assert scenario_res.status_code == 200
    assert scenario_res.json()["is_mock"] is True

    simulate_res = client.post("/api/simulate", json={"alert_id": first_alert_id})
    assert simulate_res.status_code == 200
    interventions = simulate_res.json()["interventions"]
    assert len(interventions) >= 1
    feasible_id = next(i["intervention_id"] for i in interventions if i["feasible"])

    recommend_res = client.post("/api/recommend", json={"alert_id": first_alert_id})
    assert recommend_res.status_code == 200
    assert recommend_res.json()["recommendation"]["summary"]

    approve_res = client.post(
        f"/api/alerts/{first_alert_id}/approve",
        json={"intervention_id": feasible_id, "approved_by": "QA Test"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["simulated_only"] is True
    assert approve_res.json()["new_status"] == "approved"


def test_live_engines_and_missing_models_fail_loudly(tmp_path, monkeypatch):
    """Verify missing AI models fail loudly and integrated live Decision + Backend routes return 200."""
    from data_engine.simulator import reset_simulation

    snapshot = build_mock_snapshot()
    pred = PredictionResult(
        entity_id="M-A1",
        disruption_type=DisruptionType.MACHINE_FAILURE,
        probability=0.5,
        anomaly_score=None,
        prediction_window_minutes=60,
        risk_level=RiskLevel.MEDIUM,
        contributing_factors=[],
        timestamp=snapshot.timestamp,
    )
    with pytest.raises(ModelArtifactMissingError):
        predict_disruptions(snapshot, models_dir=tmp_path / "missing_models")

    impact = calculate_business_impact(pred, snapshot)
    assert impact.affected_production_lines == ["LINE-A"]
    assert impact.estimated_financial_loss > 0

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "live_test.db"))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    reset_simulation()

    try:
        alerts = analyze_plant(snapshot)
        assert isinstance(alerts, list)

        app = create_app()
        with TestClient(app) as live_client:
            dash = live_client.get("/api/dashboard")
            assert dash.status_code == 200
            assert dash.json()["is_mock"] is False
            assert dash.json()["data_source"] == "live_pipeline"

            wf = live_client.post("/api/workflow/run")
            assert wf.status_code == 200
            body = wf.json()
            assert body["is_mock"] is False
            assert body["data_source"] == "live_pipeline"
    finally:
        reset_simulation()
        get_settings.cache_clear()
