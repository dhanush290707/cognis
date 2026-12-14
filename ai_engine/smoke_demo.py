"""Lightweight AI engine smoke-test demonstration script for Cognis.

Demonstrates:
1. Normal plant operation (no disruptions detected).
2. Machine degradation (Random Forest + Isolation Forest consolidated alert).
3. Material shortage (deterministic runway and supply gap).
4. Workforce shortage (deterministic deficit and capacity reduction).
5. Quality deviation (deterministic defect rate exceedance and trend).
6. Structured recommendation generation + deterministic fallback when NVIDIA is unavailable.

Uses existing shared schemas and ``data_engine/datasets/machine_history.csv``.
Sample ``BusinessImpact`` / ``Intervention`` objects in step 6 are strictly for
demonstrating the LLM recommendation contract (Decision Engine is owned by Member 3).

Run from project root:
    python -m ai_engine.smoke_demo
    python -m ai_engine.smoke_demo --live   # optional live NVIDIA check if key is set

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

import argparse
from datetime import timedelta
from pathlib import Path

import pandas as pd

from ai_engine.llm import (
    NvidiaLLMConfig,
    generate_recommendation_with_diagnostics,
    load_llm_config,
)
from ai_engine.pipeline import run_pipeline_with_diagnostics
from shared.enums import MachineStatus, OrderPriority
from shared.schemas import (
    BusinessImpact,
    CustomerOrder,
    Intervention,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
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


def _load_snapshot_at(ts_str: str) -> tuple[PlantSnapshot, pd.DataFrame]:
    df = pd.read_csv(DATASET_PATH)
    df["ts_dt"] = pd.to_datetime(df["timestamp"], utc=True)
    target_ts = pd.Timestamp(ts_str)

    current_rows = df[df["ts_dt"] == target_ts].sort_values("machine_id")
    history_df = df[df["ts_dt"] < target_ts].drop(columns=["ts_dt", "failure_within_60min"])
    now = target_ts.to_pydatetime()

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

    snapshot = PlantSnapshot(
        timestamp=now,
        machine_readings=readings,
        inventory=[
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
        ],
        workforce=[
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
        ],
        quality=[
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
        ],
        production_lines=[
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
        ],
        customer_orders=[
            CustomerOrder(
                order_id="ORD-105",
                production_line_id="LINE-C",
                quantity=1500,
                remaining_quantity=600,
                delivery_deadline=now + timedelta(hours=10),
                priority=OrderPriority.CRITICAL,
                delay_penalty=180000.0,
            )
        ],
    )
    return snapshot, history_df


def run_smoke_demo(*, use_live_llm: bool = False) -> None:
    """Run all Phase 1–4 AI engine scenarios and print concise diagnostics."""
    norm_snap, norm_hist = _load_snapshot_at("2026-12-03T13:50:00Z")
    deg_snap, deg_hist = _load_snapshot_at("2026-12-03T12:35:00Z")

    scenarios = [
        ("1. Normal Plant Operation", norm_snap, norm_hist, None),
        ("2. Machine Degradation (M-C1)", deg_snap, deg_hist, None),
        (
            "3. Material Shortage (MAT-POLYMER)",
            norm_snap.model_copy(
                update={
                    "inventory": [
                        InventoryStatus(
                            material_id="MAT-POLYMER",
                            production_line_id="LINE-B",
                            available_quantity=110.0,
                            hourly_consumption=120.0,
                            replenishment_eta_hours=4.0,
                            minimum_stock_level=300.0,
                        )
                    ]
                }
            ),
            norm_hist,
            None,
        ),
        (
            "4. Workforce Shortage (SHIFT-AFTERNOON)",
            norm_snap.model_copy(
                update={
                    "workforce": [
                        WorkforceStatus(
                            shift_id="SHIFT-AFTERNOON",
                            production_line_id="LINE-B",
                            required_workers=12,
                            available_workers=8,
                        )
                    ]
                }
            ),
            norm_hist,
            None,
        ),
        (
            "5. Quality Deviation (LINE-A)",
            norm_snap.model_copy(
                update={
                    "quality": [
                        QualityReading(
                            production_line_id="LINE-A",
                            timestamp=norm_snap.timestamp,
                            inspected_units=200,
                            rejected_units=13,
                            defect_rate=0.065,
                        )
                    ]
                }
            ),
            norm_hist,
            [
                QualityReading(
                    production_line_id="LINE-A",
                    timestamp=norm_snap.timestamp - timedelta(hours=1),
                    inspected_units=200,
                    rejected_units=7,
                    defect_rate=0.035,
                )
            ],
        ),
    ]

    print("=== Cognis AI Engine Smoke Demonstration ===")
    deg_prediction = None
    for label, snap, hist, hist_q in scenarios:
        diag = run_pipeline_with_diagnostics(
            snap,
            historical_readings=hist,
            historical_quality=hist_q,
        )
        print(
            f"\n[{label}] status={diag.status}, history={diag.history_status}, "
            f"alerts={len(diag.predictions)}"
        )
        for p in diag.predictions:
            print(
                f"  - {p.entity_id} ({p.disruption_type.value}): risk={p.risk_level.value}, "
                f"prob={p.probability}, anomaly_score={p.anomaly_score}, horizon={p.prediction_window_minutes}m"
            )
            if p.entity_id == "M-C1" and deg_prediction is None:
                deg_prediction = p

    if deg_prediction is not None:
        # Representative schema inputs solely for demonstrating the LLM interface
        sample_impact = BusinessImpact(
            affected_production_lines=["LINE-C"],
            affected_customer_orders=["ORD-105"],
            estimated_downtime_hours=3.0,
            estimated_units_lost=420.0,
            estimated_financial_loss=510000.0,
            expected_financial_loss=round(510000.0 * (deg_prediction.probability or 1.0), 2),
        )
        sample_interventions = [
            Intervention(
                intervention_id="INT-PM-SWAP",
                title="Preventive Bearing Swap & Reroute",
                description="45-minute bearing swap on M-C1 while shifting batch to M-C2.",
                intervention_cost=52000.0,
                estimated_residual_loss=68000.0,
                estimated_total_cost=120000.0,
                estimated_savings=340479.0,
                estimated_delay_minutes=45,
                feasible=True,
                feasibility_reason="Maintenance crew and spares available.",
            ),
            Intervention(
                intervention_id="INT-THROTTLE",
                title="Throttle Speed 25%",
                description="Reduce machine cadence until shift handover.",
                intervention_cost=15000.0,
                estimated_residual_loss=195000.0,
                estimated_total_cost=210000.0,
                estimated_savings=250479.0,
                estimated_delay_minutes=90,
                feasible=True,
                feasibility_reason="No spare parts required.",
            ),
        ]

        fallback_res = generate_recommendation_with_diagnostics(
            deg_prediction,
            sample_impact,
            sample_interventions,
            use_cache=False,
            config=NvidiaLLMConfig(api_key=""),
        )
        print(
            f"\n[6a. Deterministic Fallback Recommendation] source={fallback_res.source}, "
            f"rec_id={fallback_res.recommendation.recommended_intervention_id}, "
            f"urgency={fallback_res.recommendation.urgency.value}, "
            f"dept='{fallback_res.recommendation.suggested_department}'"
        )

        if use_live_llm:
            live_cfg = load_llm_config()
            live_res = generate_recommendation_with_diagnostics(
                deg_prediction,
                sample_impact,
                sample_interventions,
                use_cache=False,
                config=live_cfg,
            )
            print(
                f"[6b. Live NVIDIA Recommendation] source={live_res.source}, "
                f"model={live_res.model_name}, latency_ms={live_res.latency_ms}, "
                f"rec_id={live_res.recommendation.recommended_intervention_id}"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Cognis AI Engine smoke demo.")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Also test a live NVIDIA API recommendation call if NVIDIA_API_KEY is configured.",
    )
    args = parser.parse_args(argv)
    run_smoke_demo(use_live_llm=args.live)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
