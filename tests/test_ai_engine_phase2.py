"""Phase 2 tests: model loading, live ML inference, anomaly detection, operational risks, and pipeline."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from ai_engine.anomaly import detect_anomalies
from ai_engine.features import FEATURE_COLUMNS
from ai_engine.model_loader import (
    DEFAULT_MODELS_DIR,
    ModelArtifactMissingError,
    ModelCompatibilityError,
    clear_model_cache,
    load_models,
)
from ai_engine.operational_risks import (
    detect_material_shortages,
    detect_quality_deviations,
    detect_workforce_shortages,
)
from ai_engine.pipeline import (
    predict_disruptions as run_unified_pipeline,
    run_pipeline_with_diagnostics,
)
from ai_engine.predict import predict_disruptions as predict_machine_failures
from shared.enums import DisruptionType, MachineStatus, OrderPriority, RiskLevel
from shared.schemas import (
    CustomerOrder,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    PredictionResult,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)

DATASET_PATH = (
    Path(__file__).resolve().parent.parent
    / "data_engine"
    / "datasets"
    / "machine_history.csv"
)


@pytest.fixture(autouse=True)
def _reset_cache():
    clear_model_cache()
    yield
    clear_model_cache()


def _snapshot_from_csv_timestamp(
    ts_str: str,
    *,
    normal_ops: bool = True,
) -> tuple[PlantSnapshot, pd.DataFrame]:
    """Build a valid PlantSnapshot at a timestamp from machine_history.csv + causal history."""
    df = pd.read_csv(DATASET_PATH)
    df["ts_dt"] = pd.to_datetime(df["timestamp"], utc=True)
    target_ts = pd.Timestamp(ts_str)

    current_rows = df[df["ts_dt"] == target_ts].sort_values("machine_id")
    assert len(current_rows) == 9, f"Expected 9 machines at {ts_str}, found {len(current_rows)}"

    history_df = df[df["ts_dt"] < target_ts].drop(columns=["ts_dt", "failure_within_60min"])

    readings = [
        MachineReading(
            machine_id=str(row["machine_id"]),
            production_line_id=str(row["production_line_id"]),
            timestamp=row["ts_dt"].to_pydatetime(),
            temperature_c=float(row["temperature_c"]),
            vibration_mm_s=float(row["vibration_mm_s"]),
            operating_hours=float(row["operating_hours"]),
            hours_since_maintenance=float(row["hours_since_maintenance"]),
            cycle_time_seconds=float(row["cycle_time_seconds"]),
            machine_status=(
                MachineStatus.DEGRADED
                if float(row["vibration_mm_s"]) >= 3.5
                else MachineStatus.OPERATIONAL
            ),
        )
        for _, row in current_rows.iterrows()
    ]

    now = target_ts.to_pydatetime()
    lines = [
        ProductionLine(
            production_line_id="LINE-A",
            name="Precision Stamping Line A",
            target_units_per_hour=120.0,
            actual_units_per_hour=118.0,
            cost_per_downtime_hour=85000.0,
        ),
        ProductionLine(
            production_line_id="LINE-B",
            name="Polymer Molding Line B",
            target_units_per_hour=100.0,
            actual_units_per_hour=98.0,
            cost_per_downtime_hour=68000.0,
        ),
        ProductionLine(
            production_line_id="LINE-C",
            name="Final Electronics Assembly Line C",
            target_units_per_hour=140.0,
            actual_units_per_hour=138.0,
            cost_per_downtime_hour=110000.0,
        ),
    ]
    orders = [
        CustomerOrder(
            order_id="ORD-101",
            production_line_id="LINE-A",
            quantity=1000,
            remaining_quantity=300,
            delivery_deadline=now + timedelta(hours=8),
            priority=OrderPriority.HIGH,
            delay_penalty=100000.0,
        )
    ]

    if normal_ops:
        inventory = [
            InventoryStatus(
                material_id="MAT-STEEL",
                production_line_id="LINE-A",
                available_quantity=900.0,
                hourly_consumption=100.0,
                replenishment_eta_hours=3.0,
                minimum_stock_level=300.0,
            ),
            InventoryStatus(
                material_id="MAT-POLYMER",
                production_line_id="LINE-B",
                available_quantity=800.0,
                hourly_consumption=80.0,
                replenishment_eta_hours=4.0,
                minimum_stock_level=250.0,
            ),
            InventoryStatus(
                material_id="MAT-ELECTRONICS",
                production_line_id="LINE-C",
                available_quantity=950.0,
                hourly_consumption=90.0,
                replenishment_eta_hours=2.0,
                minimum_stock_level=300.0,
            ),
        ]
        workforce = [
            WorkforceStatus(
                shift_id="SHIFT-MORNING",
                production_line_id="LINE-A",
                required_workers=12,
                available_workers=12,
            ),
            WorkforceStatus(
                shift_id="SHIFT-AFTERNOON",
                production_line_id="LINE-B",
                required_workers=10,
                available_workers=10,
            ),
            WorkforceStatus(
                shift_id="SHIFT-NIGHT",
                production_line_id="LINE-C",
                required_workers=10,
                available_workers=10,
            ),
        ]
        quality = [
            QualityReading(
                production_line_id="LINE-A",
                timestamp=now,
                inspected_units=200,
                rejected_units=3,
                defect_rate=0.015,
            ),
            QualityReading(
                production_line_id="LINE-B",
                timestamp=now,
                inspected_units=200,
                rejected_units=4,
                defect_rate=0.02,
            ),
            QualityReading(
                production_line_id="LINE-C",
                timestamp=now,
                inspected_units=200,
                rejected_units=2,
                defect_rate=0.01,
            ),
        ]
    else:
        inventory = []
        workforce = []
        quality = []

    snapshot = PlantSnapshot(
        timestamp=now,
        machine_readings=readings,
        inventory=inventory,
        workforce=workforce,
        quality=quality,
        production_lines=lines,
        customer_orders=orders,
    )
    return snapshot, history_df


def test_model_loader_caching_and_feature_consistency():
    """Verify lazy loading, in-memory caching, metadata threshold, and feature ordering."""
    bundle_1 = load_models()
    bundle_2 = load_models()
    assert bundle_1 is bundle_2
    assert bundle_1.feature_names == FEATURE_COLUMNS
    assert 0.0 < bundle_1.selected_threshold < 1.0

    clear_model_cache()
    bundle_3 = load_models()
    assert bundle_3 is not bundle_1


def test_model_loader_missing_and_incompatible_errors(tmp_path):
    """Verify explicit exceptions on missing artifacts or mismatched feature metadata."""
    with pytest.raises(ModelArtifactMissingError):
        load_models(models_dir=tmp_path / "does_not_exist")

    bad_dir = tmp_path / "bad_models"
    shutil.copytree(DEFAULT_MODELS_DIR, bad_dir)
    meta_path = bad_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["feature_names"] = list(reversed(meta["feature_names"]))
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    with pytest.raises(ModelCompatibilityError, match="Feature ordering mismatch"):
        load_models(models_dir=bad_dir)


def test_single_machine_and_insufficient_history_inference():
    """Verify single-machine inference works cleanly when historical data is missing."""
    snapshot, _ = _snapshot_from_csv_timestamp("2026-12-03T13:50:00Z")
    single_snapshot = snapshot.model_copy(
        update={"machine_readings": [snapshot.machine_readings[0]]}
    )

    rf_preds = predict_machine_failures(single_snapshot, historical_readings=None)
    assert len(rf_preds) == 1
    assert rf_preds[0].entity_id == single_snapshot.machine_readings[0].machine_id
    assert 0.0 <= (rf_preds[0].probability or 0.0) <= 1.0
    assert rf_preds[0].prediction_window_minutes == 60
    assert any("Insufficient historical readings" in f for f in rf_preds[0].contributing_factors)

    diag = run_pipeline_with_diagnostics(single_snapshot, historical_readings=None)
    assert diag.history_status == "missing"
    assert diag.warnings


def test_batch_inference_normal_vs_degraded_and_no_future_leakage():
    """Verify 9-machine batch inference, anomaly scores, and zero future-data leakage."""
    normal_snap, normal_hist = _snapshot_from_csv_timestamp("2026-12-03T13:50:00Z")
    rf_normal = predict_machine_failures(normal_snap, historical_readings=normal_hist)
    if_normal = detect_anomalies(normal_snap, historical_readings=normal_hist)
    assert len(rf_normal) == 9
    assert len(if_normal) == 9
    assert all(p.probability is not None and p.risk_level == RiskLevel.LOW for p in rf_normal)
    assert all(a.probability is None and a.anomaly_score is not None for a in if_normal)

    # Normal unified pipeline reports no detected disruption
    diag_normal = run_pipeline_with_diagnostics(normal_snap, historical_readings=normal_hist)
    assert diag_normal.status == "no_disruption_detected"
    assert diag_normal.history_status == "provided"
    assert diag_normal.predictions == []

    # Future leakage check: append corrupted future readings (> snapshot.timestamp) into history
    future_corrupt = normal_hist.tail(9).copy()
    future_corrupt["timestamp"] = pd.Timestamp("2026-12-03T13:55:00Z")
    future_corrupt["temperature_c"] = 999.0
    future_corrupt["vibration_mm_s"] = 99.0
    hist_with_future = pd.concat([normal_hist, future_corrupt], ignore_index=True)

    rf_with_future = predict_machine_failures(normal_snap, historical_readings=hist_with_future)
    if_with_future = detect_anomalies(normal_snap, historical_readings=hist_with_future)
    assert [p.probability for p in rf_normal] == [p.probability for p in rf_with_future]
    assert [a.anomaly_score for a in if_normal] == [a.anomaly_score for a in if_with_future]

    # Degraded machine M-C1 in test slice (2026-12-03T12:35:00Z)
    deg_snap, deg_hist = _snapshot_from_csv_timestamp("2026-12-03T12:35:00Z")
    rf_deg = {p.entity_id: p for p in predict_machine_failures(deg_snap, historical_readings=deg_hist)}
    if_deg = {a.entity_id: a for a in detect_anomalies(deg_snap, historical_readings=deg_hist)}

    assert rf_deg["M-C1"].risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    assert (rf_deg["M-C1"].probability or 0.0) >= 0.55
    assert (if_deg["M-C1"].anomaly_score or 0.0) < 0.0

    # Consolidated pipeline must merge M-C1 RF + IF into ONE PredictionResult without duplicates
    unified = run_unified_pipeline(deg_snap, historical_readings=deg_hist)
    mc1_entries = [p for p in unified if p.entity_id == "M-C1"]
    assert len(mc1_entries) == 1
    assert mc1_entries[0].probability == rf_deg["M-C1"].probability
    assert mc1_entries[0].anomaly_score == if_deg["M-C1"].anomaly_score
    assert mc1_entries[0].disruption_type == DisruptionType.MACHINE_FAILURE


def test_material_shortage_deterministic_detection_and_edge_cases():
    """Verify material shortage metrics, gap calculation, zero consumption, and depleted edge cases."""
    now = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    inventory = [
        # Critical: runs out in 0.8h before 4.0h ETA
        InventoryStatus(
            material_id="MAT-POLYMER",
            production_line_id="LINE-B",
            available_quantity=80.0,
            hourly_consumption=100.0,
            replenishment_eta_hours=4.0,
            minimum_stock_level=200.0,
        ),
        # Safe: zero consumption with stock on hand -> no alert
        InventoryStatus(
            material_id="MAT-STEEL",
            production_line_id="LINE-A",
            available_quantity=500.0,
            hourly_consumption=0.0,
            replenishment_eta_hours=2.0,
            minimum_stock_level=200.0,
        ),
        # Already depleted even with zero consumption -> critical
        InventoryStatus(
            material_id="MAT-ELECTRONICS",
            production_line_id="LINE-C",
            available_quantity=0.0,
            hourly_consumption=0.0,
            replenishment_eta_hours=1.5,
            minimum_stock_level=100.0,
        ),
    ]

    risks = detect_material_shortages(inventory, now)
    by_id = {r.entity_id: r for r in risks}
    assert set(by_id.keys()) == {"MAT-POLYMER", "MAT-ELECTRONICS"}
    assert by_id["MAT-POLYMER"].risk_level == RiskLevel.CRITICAL
    assert by_id["MAT-POLYMER"].probability is None
    assert any("supply gap of 3.20h" in f for f in by_id["MAT-POLYMER"].contributing_factors)
    assert by_id["MAT-ELECTRONICS"].risk_level == RiskLevel.CRITICAL


def test_workforce_shortage_detection_and_zero_required_safety():
    """Verify worker deficit, availability ratio, capacity reduction, and zero-required edge case."""
    now = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    workforce = [
        WorkforceStatus(
            shift_id="SHIFT-MORNING",
            production_line_id="LINE-A",
            required_workers=10,
            available_workers=7,  # 30% reduction -> HIGH
        ),
        WorkforceStatus(
            shift_id="SHIFT-AFTERNOON",
            production_line_id="LINE-B",
            required_workers=0,  # safe zero required
            available_workers=0,
        ),
        WorkforceStatus(
            shift_id="SHIFT-NIGHT",
            production_line_id="LINE-C",
            required_workers=10,
            available_workers=5,  # 50% reduction -> CRITICAL
        ),
    ]

    risks = detect_workforce_shortages(workforce, now)
    by_id = {r.entity_id: r for r in risks}
    assert set(by_id.keys()) == {"SHIFT-MORNING", "SHIFT-NIGHT"}
    assert by_id["SHIFT-MORNING"].risk_level == RiskLevel.HIGH
    assert by_id["SHIFT-MORNING"].probability is None
    assert any("30.0%" in f for f in by_id["SHIFT-MORNING"].contributing_factors)
    assert by_id["SHIFT-NIGHT"].risk_level == RiskLevel.CRITICAL


def test_quality_deviation_detection_with_and_without_history():
    """Verify defect rate threshold comparison and causal vs missing historical trend handling."""
    now = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    current = [
        QualityReading(
            production_line_id="LINE-A",
            timestamp=now,
            inspected_units=200,
            rejected_units=12,
            defect_rate=0.06,  # > 5% -> HIGH
        ),
        QualityReading(
            production_line_id="LINE-B",
            timestamp=now,
            inspected_units=200,
            rejected_units=4,
            defect_rate=0.02,  # <= 3% -> LOW (not emitted)
        ),
    ]

    # Without history: never fabricate trend
    no_hist_risks = detect_quality_deviations(current, historical_quality=None)
    assert len(no_hist_risks) == 1
    assert no_hist_risks[0].entity_id == "LINE-A"
    assert no_hist_risks[0].risk_level == RiskLevel.HIGH
    assert no_hist_risks[0].probability is None
    assert any("unavailable" in f.lower() for f in no_hist_risks[0].contributing_factors)

    # With historical quality readings: compute real trend (+0.02/hr)
    hist_q = [
        QualityReading(
            production_line_id="LINE-A",
            timestamp=now - timedelta(hours=1),
            inspected_units=200,
            rejected_units=8,
            defect_rate=0.04,
        )
    ]
    with_hist_risks = detect_quality_deviations(current, historical_quality=hist_q)
    assert any("+2.000%/hour" in f for f in with_hist_risks[0].contributing_factors)


def test_unified_pipeline_validates_all_schemas():
    """Verify combined multi-disruption pipeline emits valid Pydantic PredictionResult objects."""
    snap, hist = _snapshot_from_csv_timestamp("2026-12-03T12:35:00Z")
    # Inject material, workforce, and quality risks into snapshot
    snap = snap.model_copy(
        update={
            "inventory": [
                InventoryStatus(
                    material_id="MAT-POLYMER",
                    production_line_id="LINE-B",
                    available_quantity=90.0,
                    hourly_consumption=120.0,
                    replenishment_eta_hours=4.0,
                    minimum_stock_level=200.0,
                )
            ],
            "workforce": [
                WorkforceStatus(
                    shift_id="SHIFT-AFTERNOON",
                    production_line_id="LINE-B",
                    required_workers=12,
                    available_workers=8,
                )
            ],
            "quality": [
                QualityReading(
                    production_line_id="LINE-B",
                    timestamp=snap.timestamp,
                    inspected_units=100,
                    rejected_units=9,
                    defect_rate=0.09,
                )
            ],
        }
    )

    predictions = run_unified_pipeline(snap, historical_readings=hist)
    assert all(isinstance(p, PredictionResult) for p in predictions)
    disruption_types = {p.disruption_type for p in predictions}
    assert DisruptionType.MACHINE_FAILURE in disruption_types
    assert DisruptionType.MATERIAL_SHORTAGE in disruption_types
    assert DisruptionType.WORKFORCE_SHORTAGE in disruption_types
    assert DisruptionType.QUALITY_DEVIATION in disruption_types
