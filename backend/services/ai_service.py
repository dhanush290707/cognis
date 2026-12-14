"""AI/ML Engine adapter service (Member 1 integration boundary).

Connects to ``ai_engine.pipeline``, ``ai_engine.predict``, ``ai_engine.anomaly``,
and ``ai_engine.llm`` when implemented. In mock mode (``USE_MOCK_DATA=true``),
falls back gracefully to deterministic, telemetry-driven mock adapters without
fabricating real ML inference when live mode is requested.
"""

from datetime import datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.schemas import MachinePredictionSummary
from shared.enums import DisruptionType, MachineStatus, RiskLevel
from shared.schemas import (
    AIRecommendation,
    BusinessImpact,
    Intervention,
    MachineReading,
    PlantSnapshot,
    PredictionResult,
)

MOCK_ADAPTER_SOURCE = "mock_adapter"

try:
    from ai_engine.anomaly import detect_anomalies as _real_detect_anomalies
    from ai_engine.llm import generate_recommendation as _real_generate_recommendation
    from ai_engine.llm import (
        generate_recommendation_with_diagnostics as _real_generate_recommendation_with_diagnostics,
    )
    from ai_engine.pipeline import predict_disruptions as _real_unified_predict
    from ai_engine.pipeline import run_ai_pipeline as _real_run_ai_pipeline
    from ai_engine.predict import predict_disruptions as _real_predict_disruptions

    _AI_ENGINE_IMPORTED = True
except ImportError:
    _real_detect_anomalies = None
    _real_generate_recommendation = None
    _real_generate_recommendation_with_diagnostics = None
    _real_unified_predict = None
    _real_run_ai_pipeline = None
    _real_predict_disruptions = None
    _AI_ENGINE_IMPORTED = False


class AIService:
    """Adapter around Member 1's AI/ML Engine with graceful fallback in mock mode."""

    def predict_and_detect(
        self,
        snapshot: PlantSnapshot,
        historical_readings: Any = None,
        historical_quality: Any = None,
        allow_mock: bool | None = None,
    ) -> tuple[list[PredictionResult], bool, str]:
        """Run disruption prediction and anomaly detection on a PlantSnapshot."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock

        if use_mock:
            return self._mock_predict_from_snapshot(snapshot), True, MOCK_ADAPTER_SOURCE

        if _AI_ENGINE_IMPORTED:
            if _real_unified_predict is not None:
                results = _real_unified_predict(
                    snapshot,
                    historical_readings=historical_readings,
                    historical_quality=historical_quality,
                )
                return results, False, "ai_engine"

            if _real_run_ai_pipeline is not None:
                results = _real_run_ai_pipeline(
                    snapshot,
                    historical_readings=historical_readings,
                    historical_quality=historical_quality,
                )
                return results, False, "ai_engine"

            if _real_predict_disruptions is not None:
                preds = _real_predict_disruptions(
                    snapshot,
                    historical_readings=historical_readings,
                )
                anomaly_map: dict[str, float] = {}
                if _real_detect_anomalies is not None:
                    for anom in _real_detect_anomalies(
                        snapshot, historical_readings=historical_readings
                    ):
                        if anom.anomaly_score is not None:
                            anomaly_map[anom.entity_id] = anom.anomaly_score
                merged = [
                    p.model_copy(
                        update={
                            "anomaly_score": p.anomaly_score
                            if p.anomaly_score is not None
                            else anomaly_map.get(p.entity_id)
                        }
                    )
                    for p in preds
                ]
                return merged, False, "ai_engine"

        raise NotImplementedError(
            "AI/ML Engine (ai_engine.pipeline.predict_disruptions) is not yet implemented."
        )

    def generate_recommendation(
        self,
        prediction: PredictionResult,
        impact: BusinessImpact,
        interventions: list[Intervention],
        allow_mock: bool | None = None,
    ) -> tuple[AIRecommendation, bool, str]:
        """Generate natural-language operational explanation and action recommendation."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock

        if use_mock:
            return (
                self._mock_generate_recommendation(prediction, impact, interventions),
                True,
                MOCK_ADAPTER_SOURCE,
            )

        if _AI_ENGINE_IMPORTED and _real_generate_recommendation_with_diagnostics is not None:
            result = _real_generate_recommendation_with_diagnostics(
                prediction, impact, interventions
            )
            source = (
                "ai_engine_llm"
                if result.source == "nvidia_llm"
                else "deterministic_fallback"
            )
            return result.recommendation, False, source

        if _AI_ENGINE_IMPORTED and _real_generate_recommendation is not None:
            rec = _real_generate_recommendation(prediction, impact, interventions)
            return rec, False, "ai_engine_llm"

        raise NotImplementedError(
            "AI Recommendation Engine (ai_engine.llm.generate_recommendation) is not yet implemented."
        )

    @staticmethod
    def to_machine_summary(prediction: PredictionResult) -> MachinePredictionSummary:
        """Convert PredictionResult into the Prompt 3 summary format."""
        is_mock_score = any("MOCK" in f for f in prediction.contributing_factors)
        anomaly_detected = bool(
            prediction.anomaly_score is not None
            and (
                prediction.anomaly_score < 0.0
                or (is_mock_score and prediction.anomaly_score >= 0.6)
            )
        )
        return MachinePredictionSummary(
            machine_id=prediction.entity_id,
            failure_probability=prediction.probability,
            risk_level=prediction.risk_level.value.upper(),
            prediction_window_minutes=prediction.prediction_window_minutes,
            anomaly_detected=anomaly_detected,
            anomaly_score=prediction.anomaly_score,
            contributing_factors=prediction.contributing_factors,
        )

    @staticmethod
    def _score_machine(machine: MachineReading) -> PredictionResult | None:
        """Compute deterministic mock prediction strictly from telemetry values."""
        factors: list[str] = []
        score = 0.15

        if machine.temperature_c >= 90.0:
            score += 0.35
            factors.append(f"High temperature ({machine.temperature_c:.1f}°C exceeds 90°C threshold)")
        elif machine.temperature_c >= 80.0:
            score += 0.18
            factors.append(f"Elevated temperature ({machine.temperature_c:.1f}°C above nominal)")

        if machine.vibration_mm_s >= 6.0:
            score += 0.25
            factors.append(f"Increasing vibration ({machine.vibration_mm_s:.1f} mm/s severe)")
        elif machine.vibration_mm_s >= 4.0:
            score += 0.12
            factors.append(f"Elevated vibration ({machine.vibration_mm_s:.1f} mm/s)")

        if machine.hours_since_maintenance >= 400.0:
            score += 0.10
            factors.append(
                f"Overdue maintenance ({machine.hours_since_maintenance:.0f}h since last service)"
            )
        elif machine.hours_since_maintenance >= 300.0:
            score += 0.05
            factors.append(
                f"Approaching maintenance interval ({machine.hours_since_maintenance:.0f}h)"
            )

        if machine.machine_status == MachineStatus.CRITICAL and score < 0.85:
            score = 0.85
        elif machine.machine_status == MachineStatus.DOWN:
            score = 0.98

        probability = round(min(0.99, score), 2)
        if probability < 0.45 and machine.machine_status == MachineStatus.OPERATIONAL:
            return None

        anomaly_score = round(min(0.98, max(0.35, probability * 0.93)), 2)
        if probability >= 0.8:
            risk_level = RiskLevel.CRITICAL
        elif probability >= 0.65:
            risk_level = RiskLevel.HIGH
        elif probability >= 0.45:
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        if not factors:
            factors.append(
                f"MOCK_ADAPTER: Telemetry drift detected on {machine.machine_id}"
            )
        else:
            factors = [f"MOCK_ADAPTER: {item}" for item in factors]

        return PredictionResult(
            entity_id=machine.machine_id,
            disruption_type=DisruptionType.MACHINE_FAILURE,
            probability=probability,
            anomaly_score=anomaly_score,
            prediction_window_minutes=60,
            risk_level=risk_level,
            contributing_factors=factors,
            timestamp=machine.timestamp,
        )

    def _mock_predict_from_snapshot(self, snapshot: PlantSnapshot) -> list[PredictionResult]:
        """Evaluate machines, inventory, workforce, and quality in mock adapter mode."""
        predictions: list[PredictionResult] = []
        now = snapshot.timestamp or datetime.now(timezone.utc)

        for machine in snapshot.machine_readings:
            if machine.machine_status == MachineStatus.MAINTENANCE:
                continue
            pred = self._score_machine(machine)
            if pred is not None:
                predictions.append(pred)

        for inv in snapshot.inventory:
            hours_left = (
                inv.available_quantity / inv.hourly_consumption
                if inv.hourly_consumption > 0
                else 99.0
            )
            if inv.available_quantity < inv.minimum_stock_level or hours_left < inv.replenishment_eta_hours:
                deficit_ratio = max(
                    0.0,
                    min(1.0, 1.0 - (inv.available_quantity / max(inv.minimum_stock_level, 1.0))),
                )
                prob = round(min(0.95, max(0.55, 0.55 + 0.4 * deficit_ratio)), 2)
                predictions.append(
                    PredictionResult(
                        entity_id=inv.material_id,
                        disruption_type=DisruptionType.MATERIAL_SHORTAGE,
                        probability=prob,
                        anomaly_score=round(prob * 0.85, 2),
                        prediction_window_minutes=60,
                        risk_level=RiskLevel.CRITICAL if prob >= 0.8 else RiskLevel.HIGH,
                        contributing_factors=[
                            f"MOCK_ADAPTER: Stock {inv.available_quantity:.0f} covers ~{hours_left:.1f}h vs {inv.replenishment_eta_hours:.1f}h ETA",
                            f"MOCK_ADAPTER: Below safety minimum ({inv.minimum_stock_level:.0f})",
                        ],
                        timestamp=now,
                    )
                )

        for wf in snapshot.workforce:
            if wf.required_workers > 0 and wf.available_workers < wf.required_workers:
                shortage_ratio = (wf.required_workers - wf.available_workers) / wf.required_workers
                if shortage_ratio >= 0.25:
                    prob = round(min(0.92, 0.5 + 0.45 * shortage_ratio), 2)
                    predictions.append(
                        PredictionResult(
                            entity_id=wf.shift_id,
                            disruption_type=DisruptionType.WORKFORCE_SHORTAGE,
                            probability=prob,
                            anomaly_score=round(prob * 0.8, 2),
                            prediction_window_minutes=60,
                            risk_level=RiskLevel.HIGH if prob >= 0.65 else RiskLevel.MEDIUM,
                            contributing_factors=[
                                f"MOCK_ADAPTER: Only {wf.available_workers}/{wf.required_workers} operators available on {wf.production_line_id}",
                            ],
                            timestamp=now,
                        )
                    )

        for q in snapshot.quality:
            if q.defect_rate >= 0.08:
                prob = round(min(0.94, 0.5 + q.defect_rate * 2.0), 2)
                predictions.append(
                    PredictionResult(
                        entity_id=q.production_line_id,
                        disruption_type=DisruptionType.QUALITY_DEVIATION,
                        probability=prob,
                        anomaly_score=round(prob * 0.82, 2),
                        prediction_window_minutes=60,
                        risk_level=RiskLevel.HIGH if prob >= 0.65 else RiskLevel.MEDIUM,
                        contributing_factors=[
                            f"MOCK_ADAPTER: Defect rate {q.defect_rate * 100:.1f}% ({q.rejected_units}/{q.inspected_units} rejected)",
                        ],
                        timestamp=now,
                    )
                )

        return predictions

    @staticmethod
    def _mock_generate_recommendation(
        prediction: PredictionResult,
        impact: BusinessImpact,
        interventions: list[Intervention],
    ) -> AIRecommendation:
        """Build a transparent, data-grounded mock AIRecommendation."""
        feasible_options = [i for i in interventions if i.feasible]
        best = max(
            feasible_options or interventions,
            key=lambda item: item.estimated_savings,
            default=None,
        )
        best_id = best.intervention_id if best else "INT-NONE"
        best_title = best.title if best else "Manual inspection"
        best_savings = best.estimated_savings if best else 0.0
        best_cost = best.intervention_cost if best else 0.0
        lines_str = ", ".join(impact.affected_production_lines) or "target line"
        prob_pct = (
            f"{round(prediction.probability * 100)}%"
            if prediction.probability is not None
            else "elevated"
        )

        dept_map = {
            DisruptionType.MACHINE_FAILURE: "Predictive Maintenance & Line Operations",
            DisruptionType.MATERIAL_SHORTAGE: "Supply Chain & Warehouse Logistics",
            DisruptionType.WORKFORCE_SHORTAGE: "Plant HR & Shift Operations",
            DisruptionType.QUALITY_DEVIATION: "Quality Assurance & Process Engineering",
        }

        return AIRecommendation(
            summary=(
                f"[MOCK ADAPTER] {prediction.entity_id} shows a {prob_pct} probability of "
                f"{prediction.disruption_type.value.replace('_', ' ')} within "
                f"{prediction.prediction_window_minutes} min, impacting {lines_str}."
            ),
            likely_root_causes=[
                factor.replace("MOCK_ADAPTER: ", "") for factor in prediction.contributing_factors
            ]
            or ["Elevated telemetry anomaly detected"],
            recommended_intervention_id=best_id,
            reasoning=(
                f"Recommended action '{best_title}' costs ₹{best_cost:,.0f} and yields "
                f"the highest net expected savings of ₹{best_savings:,.0f} compared with "
                f"unmitigated downtime across {lines_str}."
            ),
            urgency=prediction.risk_level,
            suggested_department=dept_map.get(prediction.disruption_type, "Plant Operations"),
        )

    def get_module_status(self) -> dict[str, Any]:
        """Report whether the real AI Engine module is importable."""
        return {
            "imported": _AI_ENGINE_IMPORTED,
            "module": "ai_engine.pipeline",
            "nvidia_configured": get_settings().nvidia_configured,
        }


ai_service = AIService()
