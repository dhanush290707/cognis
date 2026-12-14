"""End-to-end and unit tests for Decision Engine Phase 3 (Risk Prioritization & Pipeline).

Covers:
- Risk severity ordering (CRITICAL > HIGH > MEDIUM > LOW).
- Financial loss prioritization (expected_financial_loss and fallback to
  estimated_financial_loss when probability=None).
- Stable ordering when priorities are equal and non-mutation of inputs.
- Empty prediction/alert lists.
- Multiple simultaneous disruptions across all 5 disruption categories.
- Preservation of probability=None and anomaly scores (never treated as probs).
- End-to-end pipeline + backend decision summary compatibility.
- Honest exception propagation without silent fake results.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from backend.services.orchestrator import build_mock_snapshot
from decision_engine.pipeline import (
    evaluate_disruptions,
    select_alert_recommended_intervention,
    summarize_alert_decisions,
)
from decision_engine.risk import prioritize_alerts
from shared.enums import AlertStatus, DisruptionType, RiskLevel
from shared.schemas import (
    BusinessImpact,
    DisruptionAlert,
    Intervention,
    PredictionResult,
)


def _make_alert(
    alert_id: str,
    entity_id: str,
    risk_level: RiskLevel,
    *,
    estimated_loss: float,
    expected_loss: float | None = None,
    lines: list[str] | None = None,
    orders: list[str] | None = None,
    feasible: bool = True,
    savings: float = 10000.0,
) -> DisruptionAlert:
    now = datetime(2026, 12, 14, 7, 30, 0, tzinfo=timezone.utc)
    return DisruptionAlert(
        alert_id=alert_id,
        prediction=PredictionResult(
            entity_id=entity_id,
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.8 if expected_loss is not None else None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=risk_level,
            contributing_factors=["Test"],
            timestamp=now,
        ),
        business_impact=BusinessImpact(
            affected_production_lines=lines or ["LINE-A"],
            affected_customer_orders=orders or ["ORD-101"],
            estimated_downtime_hours=1.0,
            estimated_units_lost=100.0,
            estimated_financial_loss=estimated_loss,
            expected_financial_loss=expected_loss,
        ),
        interventions=[
            Intervention(
                intervention_id=f"INT-{alert_id}",
                title="Test Action",
                description="Test action description",
                intervention_cost=5000.0,
                estimated_residual_loss=max(0.0, estimated_loss - savings - 5000.0),
                estimated_total_cost=max(0.0, estimated_loss - savings),
                estimated_savings=savings,
                estimated_delay_minutes=15,
                feasible=feasible,
                feasibility_reason="Test feasibility",
            )
        ],
        recommendation=None,
        status=AlertStatus.OPEN,
        created_at=now,
    )


def test_risk_severity_ordering():
    """Verify CRITICAL > HIGH > MEDIUM > LOW regardless of financial magnitude."""
    low = _make_alert("A-LOW", "M-1", RiskLevel.LOW, estimated_loss=900000.0)
    med = _make_alert("A-MED", "M-2", RiskLevel.MEDIUM, estimated_loss=500000.0)
    high = _make_alert("A-HIGH", "M-3", RiskLevel.HIGH, estimated_loss=200000.0)
    crit = _make_alert("A-CRIT", "M-4", RiskLevel.CRITICAL, estimated_loss=50000.0)

    ranked = prioritize_alerts([low, high, crit, med])
    assert [a.alert_id for a in ranked] == ["A-CRIT", "A-HIGH", "A-MED", "A-LOW"]


def test_financial_loss_prioritization_and_fallback():
    """Verify exposure ordering uses expected_financial_loss with fallback to estimated_financial_loss."""
    high_det_big = _make_alert(
        "A-DET-BIG",
        "MAT-POLYMER",
        RiskLevel.HIGH,
        estimated_loss=265000.0,
        expected_loss=None,
    )
    high_ml_mid = _make_alert(
        "A-ML-MID",
        "M-A2",
        RiskLevel.HIGH,
        estimated_loss=200000.0,
        expected_loss=160000.0,
    )
    high_det_small = _make_alert(
        "A-DET-SMALL",
        "LINE-B",
        RiskLevel.HIGH,
        estimated_loss=15000.0,
        expected_loss=None,
    )

    ranked = prioritize_alerts([high_det_small, high_ml_mid, high_det_big])
    assert [a.alert_id for a in ranked] == ["A-DET-BIG", "A-ML-MID", "A-DET-SMALL"]


def test_stable_ordering_and_alert_immutability():
    """Equal-priority alerts preserve input order stably and original objects are untouched."""
    first = _make_alert("ALT-FIRST", "M-1", RiskLevel.HIGH, estimated_loss=100000.0)
    second = _make_alert("ALT-SECOND", "M-2", RiskLevel.HIGH, estimated_loss=100000.0)
    original_snapshot = [first.model_dump(), second.model_dump()]

    ranked_1 = prioritize_alerts([first, second])
    ranked_2 = prioritize_alerts([second, first])

    assert [a.alert_id for a in ranked_1] == ["ALT-FIRST", "ALT-SECOND"]
    assert [a.alert_id for a in ranked_2] == ["ALT-SECOND", "ALT-FIRST"]
    assert [first.model_dump(), second.model_dump()] == original_snapshot


def test_empty_prediction_and_alert_lists():
    """Empty inputs must return empty lists cleanly."""
    snapshot = build_mock_snapshot()
    assert prioritize_alerts([]) == []
    assert evaluate_disruptions([], snapshot) == []


def test_end_to_end_pipeline_all_five_categories_and_immutability():
    """Run full pipeline across all 5 disruption categories preserving immutability and prob=None."""
    snapshot = build_mock_snapshot()
    snapshot_json_before = snapshot.model_dump_json()
    t0 = snapshot.timestamp

    predictions = [
        PredictionResult(
            entity_id="LINE-B",
            disruption_type=DisruptionType.QUALITY_DEVIATION,
            probability=None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Defect rate 6.88% > 3.0%"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="M-B2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=None,
            anomaly_score=-0.11,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Isolation Forest anomaly score -0.11"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="SHIFT-AFTERNOON",
            disruption_type=DisruptionType.WORKFORCE_SHORTAGE,
            probability=None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.MEDIUM,
            contributing_factors=["10/12 workers on LINE-B"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="MAT-POLYMER",
            disruption_type=DisruptionType.MATERIAL_SHORTAGE,
            probability=None,
            anomaly_score=None,
            prediction_window_minutes=60,
            risk_level=RiskLevel.HIGH,
            contributing_factors=["Stockout in 1.5h vs 4.0h ETA"],
            timestamp=t0,
        ),
        PredictionResult(
            entity_id="M-A2",
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=0.84,
            anomaly_score=-0.14,
            prediction_window_minutes=60,
            risk_level=RiskLevel.CRITICAL,
            contributing_factors=["RF failure probability 0.84"],
            timestamp=t0,
        ),
    ]
    preds_before = [p.model_dump_json() for p in predictions]

    alerts = evaluate_disruptions(predictions, snapshot, created_at=t0)

    # Original snapshot and predictions untouched
    assert snapshot.model_dump_json() == snapshot_json_before
    assert [p.model_dump_json() for p in predictions] == preds_before

    assert len(alerts) == 5
    # Priority order: CRITICAL (M-A2) first; then HIGH sorted by exposure
    # (MAT-POLYMER 265k > LINE-B 14.46k > M-B2 5.67k); then MEDIUM (SHIFT-AFTERNOON)
    assert [a.prediction.entity_id for a in alerts] == [
        "M-A2",
        "MAT-POLYMER",
        "LINE-B",
        "M-B2",
        "SHIFT-AFTERNOON",
    ]
    assert all(a.recommendation is None for a in alerts)
    assert all(a.status == AlertStatus.OPEN for a in alerts)

    by_entity = {a.prediction.entity_id: a for a in alerts}

    # Verify probability=None & anomaly score semantics preserved
    assert by_entity["M-A2"].business_impact.expected_financial_loss == pytest.approx(
        85000.0 * 0.84, abs=0.02
    )
    for op_entity in ("MAT-POLYMER", "LINE-B", "M-B2", "SHIFT-AFTERNOON"):
        assert by_entity[op_entity].prediction.probability is None
        assert by_entity[op_entity].business_impact.expected_financial_loss is None
    assert by_entity["M-B2"].prediction.anomaly_score == pytest.approx(-0.11)

    # Verify feasibility constraints preserved in pipeline outputs
    mat_transfer = next(
        i for i in by_entity["MAT-POLYMER"].interventions if i.intervention_id.endswith("TRANSFER")
    )
    assert mat_transfer.feasible is False
    crit_no_action = next(
        i for i in by_entity["M-A2"].interventions if i.intervention_id.endswith("NO-ACTION")
    )
    assert crit_no_action.feasible is False

    # Verify backend summary helper provides business impact, interventions & selection
    summaries = summarize_alert_decisions(alerts)
    assert len(summaries) == 5
    for alert, summary in zip(alerts, summaries):
        best = select_alert_recommended_intervention(alert)
        assert best is not None
        assert summary["selected_intervention"]["intervention_id"] == best.intervention_id
        assert summary["requires_human_review"] is False


def test_pipeline_error_handling_does_not_fabricate_results():
    """Invalid inputs or internal impact errors must raise rather than faking alerts."""
    snapshot = build_mock_snapshot()

    with pytest.raises(TypeError):
        evaluate_disruptions([], "not-a-snapshot")  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        evaluate_disruptions(["not-a-prediction"], snapshot)  # type: ignore[list-item]

    pred = PredictionResult(
        entity_id="M-A2",
        disruption_type=DisruptionType.MACHINE_FAILURE,
        probability=0.84,
        anomaly_score=None,
        prediction_window_minutes=60,
        risk_level=RiskLevel.CRITICAL,
        contributing_factors=[],
        timestamp=snapshot.timestamp,
    )

    with patch(
        "decision_engine.pipeline.calculate_business_impact",
        side_effect=RuntimeError("Simulated impact engine failure"),
    ):
        with pytest.raises(RuntimeError, match="Simulated impact engine failure"):
            evaluate_disruptions([pred], snapshot)
