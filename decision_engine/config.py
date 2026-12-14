"""Configurable prototype assumptions for the Cognis Decision Intelligence Engine.

Centralizes all operational, scheduling, and financial assumptions used by
``decision_engine/dependency_graph.py`` and ``decision_engine/impact.py`` so no
magic constants are scattered across impact or graph calculations.

All financial amounts are in INR. Where the shared schema lacks explicit cost
parameters (such as per-unit scrap/rework cost or repair duration), clearly
documented prototype assumptions are used.

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class DecisionEngineConfig:
    """Centralized configuration for Phase 1 dependency graph and impact calculations."""

    # ------------------------------------------------------------------
    # Machine failure & anomaly assumptions
    # ------------------------------------------------------------------
    # Estimated repair duration (hours) for a predicted/confirmed machine failure.
    machine_repair_duration_hours: float = 3.0

    # How a single machine failure impacts its parent production line:
    # - "proportional": reduces line capacity by 1 / (number of machines on that line)
    # - "full_stop": assumes a single machine failure halts 100% of its parent line
    machine_line_impact_mode: Literal["proportional", "full_stop"] = "proportional"

    # Fallback machine-to-line capacity share when a line has no other machine records.
    default_machine_capacity_share: float = 1.0

    # Isolation Forest anomaly-only assessment/inspection duration (hours).
    # Anomalies are treated as operational warning signals requiring inspection,
    # not confirmed full machine breakdowns.
    anomaly_inspection_duration_hours: float = 0.5

    # Fraction of the machine's capacity share impacted during anomaly inspection.
    anomaly_inspection_capacity_factor: float = 0.5

    # Must stay aligned with AI Engine's metadata selected_threshold (0.35) to
    # distinguish RF failure model estimates from IF anomaly-only predictions
    # when both scores appear on a consolidated PredictionResult.
    rf_activation_threshold: float = 0.35

    # ------------------------------------------------------------------
    # Workforce & quality assessment horizons
    # ------------------------------------------------------------------
    # Standard shift assessment period (hours) for workforce shortage impact.
    # Prototype assumption: workforce availability ratio approximates line capacity.
    workforce_assessment_horizon_hours: float = 8.0

    # Containment/assessment period (hours) for quality deviation impact.
    quality_assessment_horizon_hours: float = 4.0

    # Acceptable defect rate ratio in [0.0, 1.0], aligned with
    # ai_engine.risk_config.DEFAULT_RISK_POLICY.quality_acceptable_defect_rate (3%).
    quality_acceptable_defect_rate: float = 0.03

    # Prototype assumption for direct rework/scrap handling cost per excess
    # rejected unit (INR/unit), used only for quality deviations because
    # shared schemas do not define per-unit material/rework cost.
    scrap_or_rework_cost_per_unit_inr: float = 300.0

    # ------------------------------------------------------------------
    # Material shortage assumptions
    # ------------------------------------------------------------------
    # Fraction of dependent line capacity lost during a raw-material stockout gap.
    material_stockout_capacity_reduction: float = 1.0

    # ------------------------------------------------------------------
    # Phase 2: What-if intervention simulation assumptions (prototype INR)
    # Note: All intervention costs, durations, and effectiveness factors
    # below are prototype scenario assumptions, not real vendor quotations.
    # ------------------------------------------------------------------

    # Machine Failure interventions
    pm_cost_inr: float = 35000.0
    pm_duration_hours: float = 0.75
    pm_min_staffing_ratio: float = 0.5

    load_reduction_cost_inr: float = 10000.0
    load_reduction_duration_hours: float = 2.0
    load_reduction_throttle_fraction: float = 0.35
    load_reduction_residual_risk_factor: float = 0.25

    reallocation_setup_cost_inr: float = 28000.0
    reallocation_changeover_hours: float = 0.5
    reallocation_min_spare_coverage_ratio: float = 0.5

    # Machine Anomaly interventions
    anomaly_inspection_cost_inr: float = 6500.0
    anomaly_inspection_mitigation_factor: float = 0.35  # residual fraction after inspection

    anomaly_monitoring_cost_inr: float = 2500.0
    anomaly_monitoring_residual_factor: float = 0.65

    anomaly_throttle_cost_inr: float = 4500.0
    anomaly_throttle_duration_hours: float = 1.0
    anomaly_throttle_fraction: float = 0.25
    anomaly_throttle_residual_factor: float = 0.30

    # Material Shortage interventions
    expedited_shipping_cost_inr: float = 32000.0
    expedite_eta_reduction_factor: float = 0.60  # reduces remaining ETA by 60%
    expedite_min_eta_hours: float = 1.0

    material_transfer_cost_inr: float = 14000.0
    material_transfer_setup_hours: float = 0.25

    material_throttle_cost_inr: float = 8000.0
    material_throttle_fraction: float = 0.40

    # Workforce Shortage interventions
    workforce_reallocation_cost_inr: float = 9000.0
    workforce_reallocation_handover_hours: float = 0.25

    workforce_reschedule_cost_inr: float = 12000.0
    workforce_reschedule_recovery_factor: float = 0.50

    extra_staff_cost_per_worker_inr: float = 4500.0
    extra_staff_mobilization_hours: float = 1.0
    max_overtime_workers_available: int = 4

    # Quality Deviation interventions
    quality_inspection_adjustment_cost_inr: float = 15000.0
    quality_adjustment_downtime_hours: float = 0.5
    quality_adjustment_effectiveness: float = 0.85  # reduces excess defect rate by 85%

    quality_sampling_cost_inr: float = 7500.0
    quality_sampling_effectiveness: float = 0.45

    quality_speed_change_cost_inr: float = 5000.0
    quality_speed_reduction_fraction: float = 0.20
    quality_speed_defect_reduction_factor: float = 0.65

    quality_suspension_admin_cost_inr: float = 4000.0


DEFAULT_DECISION_CONFIG = DecisionEngineConfig()
