"""Regression tests enforcing human-in-the-loop approval semantics in Cognis."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.database import get_session, init_db
from backend.main import create_app
from backend.models.database_models import get_intervention_history, upsert_alert_records
from backend.services.data_service import data_service
from backend.services.integration_service import integration_service
from data_engine.simulator import reset_simulation
from shared.enums import AlertStatus, DisruptionType, RiskLevel
from shared.schemas import BusinessImpact, DisruptionAlert, Intervention, PredictionResult


@pytest.fixture()
def mock_mode_client(tmp_path, monkeypatch):
    """Isolated TestClient running backend mock-adapter mode with fresh SQLite."""
    db_file = tmp_path / "hitl_mock.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "true")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    data_service.reset_mock_state()

    app = create_app()
    with TestClient(app) as client:
        yield client, db_file

    data_service.reset_mock_state()
    get_settings.cache_clear()


@pytest.fixture()
def live_mode_client(tmp_path, monkeypatch):
    """Isolated TestClient running live Data + AI mode with fresh SQLite."""
    db_file = tmp_path / "hitl_live.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    get_settings.cache_clear()
    reset_simulation()

    app = create_app()
    with TestClient(app) as client:
        yield client, db_file

    reset_simulation()
    get_settings.cache_clear()


def test_scenario_injection_never_auto_approves_and_repeats_stay_open(mock_mode_client):
    """Ensure scenario injection, recommend, and polling keep alerts OPEN even after prior approvals."""
    client, db_file = mock_mode_client

    # 1. Inject first scenario on M-A1 -> alert MUST start open
    res1 = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A1", "severity": 0.85},
    )
    assert res1.status_code == 200
    alert1 = next(a for a in res1.json()["generated_alerts"] if a["prediction"]["entity_id"] == "M-A1")
    assert alert1["status"] == "open"
    alert1_id = alert1["alert_id"]

    # 2. Automatic impact/simulate/recommend + polling MUST NOT mark alert1 as approved
    assert client.get(f"/api/alerts/{alert1_id}/impact").status_code == 200
    sim1 = client.post("/api/simulate", json={"alert_id": alert1_id})
    assert sim1.status_code == 200
    best_id = sim1.json()["best_intervention_id"]
    assert best_id is not None

    rec1 = client.post("/api/recommend", json={"alert_id": alert1_id})
    assert rec1.status_code == 200
    assert rec1.json()["recommendation"]["recommended_intervention_id"] == best_id

    for path in ("/api/dashboard", "/api/alerts"):
        polled = client.get(path)
        assert polled.status_code == 200
        key = "top_alerts" if "dashboard" in path else "alerts"
        matched = next(a for a in polled.json()[key] if a["alert_id"] == alert1_id)
        assert matched["status"] == "open"

    # Zero approval audit entries exist before explicit human confirmation
    assert client.get("/api/alerts/approvals").json()["total_count"] == 0

    # 3. Explicit approval transitions alert1 -> approved
    approve1 = client.post(
        f"/api/alerts/{alert1_id}/approve",
        json={"intervention_id": best_id, "approved_by": "Plant Supervisor"},
    )
    assert approve1.status_code == 200
    assert approve1.json()["new_status"] == "approved"
    assert client.get(f"/api/alerts/approvals?alert_id={alert1_id}").json()["total_count"] == 1

    # 4. Re-inject a new scenario for the SAME entity M-A1 -> MUST get a fresh OPEN alert
    res2 = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A1", "severity": 0.9},
    )
    assert res2.status_code == 200
    alert2 = next(a for a in res2.json()["generated_alerts"] if a["prediction"]["entity_id"] == "M-A1")
    assert alert2["alert_id"] != alert1_id
    assert alert2["status"] == "open"

    # Polling afterwards preserves the new alert as OPEN (never inherits alert1's approval)
    alerts_after = client.get("/api/alerts").json()["alerts"]
    polled2 = next(a for a in alerts_after if a["alert_id"] == alert2["alert_id"])
    assert polled2["status"] == "open"

    with sqlite3_check(db_file) as count:
        assert count == 1


class sqlite3_check:
    def __init__(self, db_file):
        self.db_file = db_file

    def __enter__(self):
        init_db(str(self.db_file))
        self.session_cm = get_session(str(self.db_file))
        self.session = self.session_cm.__enter__()
        return len(get_intervention_history(self.session))

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.session_cm.__exit__(exc_type, exc_val, exc_tb)


def test_live_mode_scenario_injection_never_auto_approves(live_mode_client):
    """Ensure live mode scenario injection and repeated runs generate OPEN alerts only."""
    client, db_file = live_mode_client

    res1 = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A1", "severity": 0.85},
    )
    assert res1.status_code == 200
    alert1 = next(a for a in res1.json()["generated_alerts"] if a["prediction"]["entity_id"] == "M-A1")
    assert alert1["status"] == "open"

    # Simulate an older approved alert in SQLite for the same entity before reinjecting
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    stale_approved = DisruptionAlert(
        alert_id="ALT-M-A1-MAC-01",
        prediction=PredictionResult(
            entity_id="M-A1",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.85,
            anomaly_score=-0.18,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=["Historical test alert"],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=["LINE-A"],
            affected_customer_orders=[],
            estimated_downtime_hours=2.0,
            estimated_units_lost=80.0,
            estimated_financial_loss=100000.0,
            expected_financial_loss=85000.0,
        ),
        interventions=[],
        recommendation=None,
        status=AlertStatus.APPROVED,
        created_at=now,
    )
    with get_session(str(db_file)) as session:
        upsert_alert_records(session, [stale_approved], preserve_existing_status=True)

    # Inject a new scenario on M-A1 -> must NEVER inherit APPROVED status from stale row
    res2 = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A1", "severity": 0.9},
    )
    assert res2.status_code == 200
    alert2 = next(a for a in res2.json()["generated_alerts"] if a["prediction"]["entity_id"] == "M-A1")
    assert alert2["alert_id"] != stale_approved.alert_id
    assert alert2["status"] == "open"

    # Polling live dashboard/alerts preserves OPEN status
    dash = client.get("/api/dashboard").json()
    matched = next(a for a in dash["top_alerts"] if a["alert_id"] == alert2["alert_id"])
    assert matched["status"] == "open"

    # Invalid intervention ID in live mode must be rejected cleanly with 422
    bad_res = client.post(
        f"/api/alerts/{alert2['alert_id']}/approve",
        json={"intervention_id": "INT-FAKE", "approved_by": "Supervisor"},
    )
    assert bad_res.status_code == 422

    # Explicit human approval of a real feasible intervention succeeds and persists
    feasible_id = next(i["intervention_id"] for i in alert2["interventions"] if i["feasible"])
    app_res = client.post(
        f"/api/alerts/{alert2['alert_id']}/approve",
        json={"intervention_id": feasible_id, "approved_by": "Supervisor"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["new_status"] == "approved"
    assert app_res.json()["simulated_only"] is True

    # A subsequent scenario injection on the same entity starts OPEN again (never inherits APPROVED)
    res3 = client.post(
        "/api/scenario",
        json={"scenario_type": "machine_degradation", "entity_id": "M-A1", "severity": 0.92},
    )
    assert res3.status_code == 200
    alert3 = next(a for a in res3.json()["generated_alerts"] if a["prediction"]["entity_id"] == "M-A1")
    assert alert3["alert_id"] != alert2["alert_id"]
    assert alert3["status"] == "open"


def test_backend_validates_intervention_feasibility_and_alert_identity(mock_mode_client):
    """Verify backend approval rejects unknown alerts, unknown IDs, infeasible IDs, and HUMAN_REVIEW_REQUIRED."""
    client, db_file = mock_mode_client

    # Unknown alert ID -> 404
    missing = client.post(
        "/api/alerts/ALT-NONEXISTENT-999/approve",
        json={"intervention_id": "INT-ANY", "approved_by": "Supervisor"},
    )
    assert missing.status_code == 404

    alerts = client.get("/api/alerts").json()["alerts"]
    target = alerts[0]
    alert_id = target["alert_id"]

    # HUMAN_REVIEW_REQUIRED -> 422
    human_review = client.post(
        f"/api/alerts/{alert_id}/approve",
        json={"intervention_id": "HUMAN_REVIEW_REQUIRED", "approved_by": "Supervisor"},
    )
    assert human_review.status_code == 422

    # Unknown intervention ID not belonging to alert -> 422
    unknown_int = client.post(
        f"/api/alerts/{alert_id}/approve",
        json={"intervention_id": "INT-DOES-NOT-BELONG", "approved_by": "Supervisor"},
    )
    assert unknown_int.status_code == 422

    # Infeasible intervention -> 422
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    infeasible_alert = DisruptionAlert(
        alert_id="ALT-INFEASIBLE-TEST-01",
        prediction=PredictionResult(
            entity_id="M-C1",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.75,
            anomaly_score=-0.12,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Test"],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=["LINE-C"],
            affected_customer_orders=[],
            estimated_downtime_hours=1.5,
            estimated_units_lost=60.0,
            estimated_financial_loss=80000.0,
            expected_financial_loss=60000.0,
        ),
        interventions=[
            Intervention(
                intervention_id="INT-BLOCKED-OPTION",
                title="Spare Replacement Unavailable",
                description="Requires backordered part.",
                intervention_cost=20000.0,
                estimated_residual_loss=10000.0,
                estimated_total_cost=30000.0,
                estimated_savings=30000.0,
                estimated_delay_minutes=30,
                feasible=False,
                feasibility_reason="Spare inventory depleted.",
            )
        ],
        recommendation=None,
        status=AlertStatus.OPEN,
        created_at=now,
    )
    with get_session(str(db_file)) as session:
        upsert_alert_records(session, [infeasible_alert], preserve_existing_status=True)

    infeasible_res = client.post(
        "/api/alerts/ALT-INFEASIBLE-TEST-01/approve",
        json={"intervention_id": "INT-BLOCKED-OPTION", "approved_by": "Supervisor"},
    )
    assert infeasible_res.status_code == 422

    # Alert remains OPEN after all rejected approval attempts
    assert integration_service is not None
    refreshed = client.get("/api/alerts").json()["alerts"]
    assert all(a["status"] == "open" for a in refreshed if a["alert_id"] == alert_id)
