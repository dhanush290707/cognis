"""End-to-end orchestration service connecting Data, AI/ML, and Decision engines.

Implements the 10-step PlantPulse AI / Cognis workflow:
1. Obtain manufacturing snapshot from Data Engine (``data_service``).
2. Pass machine and operational data to AI/ML Engine (``ai_service``).
3. Receive failure probabilities, anomaly scores, and contributing factors.
4. Pass disruption predictions to Decision Engine (``decision_service``).
5. Calculate expected financial loss, affected lines, affected orders, delay, and risk priority.
6. Generate alternative preventive interventions.
7. Compare intervention costs and expected residual losses.
8. Send structured results to AI recommendation service for natural language explanation.
9. Persist snapshot, disruption alerts, and recommendations in SQLite.
10. Return complete structured response to FastAPI routes and React frontend.
"""

from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
import threading

from fastapi import HTTPException, status

from ai_engine.llm import HUMAN_REVIEW_INTERVENTION_ID, can_approve_intervention_id
from backend.config import get_settings
from backend.database import get_session, init_db
from decision_engine.impact import calculate_portfolio_exposure_inr
from decision_engine.what_if import select_best_intervention
from backend.models.database_models import (
    get_alert_record,
    get_intervention_history,
    get_latest_scenario_epochs_by_entity,
    get_latest_snapshot_record,
    list_alert_records,
    record_intervention_approval,
    record_scenario_event,
    save_snapshot_record,
    update_alert_recommendation,
    update_alert_status,
    upsert_alert_records,
)
from backend.schemas import WorkflowResponse
from backend.services.ai_service import ai_service
from backend.services.data_service import data_service
from backend.services.decision_service import decision_service
from shared.enums import AlertStatus, MachineStatus, RiskLevel, ScenarioType
from shared.schemas import (
    AIRecommendation,
    AlertImpactResponse,
    ApproveInterventionResponse,
    BusinessImpact,
    DashboardKPIs,
    DashboardResponse,
    DisruptionAlert,
    Intervention,
    PlantSnapshot,
    ScenarioResponse,
    SimulateResponse,
)


def compute_kpis(snapshot: PlantSnapshot, alerts: list[DisruptionAlert]) -> DashboardKPIs:
    """Compute top-level plant KPIs from a PlantSnapshot and prioritized DisruptionAlerts."""
    total_target = sum(line.target_units_per_hour for line in snapshot.production_lines)
    total_actual = sum(line.actual_units_per_hour for line in snapshot.production_lines)
    oee_approx = round((total_actual / total_target) * 100.0, 1) if total_target > 0 else 0.0
    open_alerts = [
        a for a in alerts if a.status in (AlertStatus.OPEN, AlertStatus.ACKNOWLEDGED)
    ]
    critical_machines = sum(
        1
        for m in snapshot.machine_readings
        if m.machine_status in (MachineStatus.CRITICAL, MachineStatus.DOWN)
    )
    total_expected_loss = calculate_portfolio_exposure_inr(open_alerts)
    return DashboardKPIs(
        overall_oee_percent=min(100.0, max(0.0, oee_approx)),
        active_alerts_count=len(open_alerts),
        critical_machines_count=critical_machines,
        total_expected_loss_inr=round(total_expected_loss, 2),
    )


def analyze_snapshot_live(snapshot: PlantSnapshot) -> list[DisruptionAlert]:
    """Execute live-only AI + Decision pipeline on an existing snapshot (never mocks)."""
    hist_machines, hist_quality = data_service.get_history_context(allow_mock=False)
    predictions, _, _ = ai_service.predict_and_detect(
        snapshot,
        historical_readings=hist_machines,
        historical_quality=hist_quality,
        allow_mock=False,
    )
    alerts, _, _ = decision_service.evaluate_disruptions(
        predictions, snapshot, allow_mock=False
    )
    enriched: list[DisruptionAlert] = []
    for idx, alert in enumerate(alerts):
        if idx == 0 or alert.prediction.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH):
            try:
                rec, _, _ = ai_service.generate_recommendation(
                    alert.prediction,
                    alert.business_impact,
                    alert.interventions,
                    allow_mock=False,
                )
                alert = alert.model_copy(update={"recommendation": rec})
            except NotImplementedError:
                pass
        enriched.append(alert)
    return enriched


class IntegrationService:
    """Single orchestration facade used by all FastAPI routes."""

    _MAX_SCENARIO_IDEMPOTENCY_ENTRIES = 128

    def __init__(self) -> None:
        self._scenario_lock = threading.Lock()
        self._scenario_idempotency: OrderedDict[tuple[str, str], ScenarioResponse] = OrderedDict()

    def run_end_to_end_workflow(
        self,
        allow_mock: bool | None = None,
        snapshot_override: PlantSnapshot | None = None,
        persist: bool = True,
        require_decision: bool = True,
        generate_recommendations: bool = True,
    ) -> WorkflowResponse:
        """Execute all 10 steps of the PlantPulse AI workflow and return complete results."""
        settings = get_settings()
        use_mock = settings.use_mock_data if allow_mock is None else allow_mock
        steps_completed: list[str] = []

        # STEP 1: Obtain plant snapshot from Data Engine
        if snapshot_override is not None:
            snapshot = snapshot_override
            is_mock = use_mock
            data_source = "mock_adapter" if is_mock else "data_engine"
        else:
            snapshot, is_mock, data_source = data_service.get_snapshot(allow_mock=use_mock)
        steps_completed.append("1_data_snapshot_retrieved")

        # STEP 2 & 3: Pass operational data (+ optional history) to AI/ML Engine
        hist_machines, hist_quality = data_service.get_history_context(allow_mock=use_mock)
        predictions, ai_is_mock, ai_source = ai_service.predict_and_detect(
            snapshot,
            historical_readings=hist_machines,
            historical_quality=hist_quality,
            allow_mock=use_mock,
        )
        is_mock = is_mock or ai_is_mock
        steps_completed.append("2_3_ai_predictions_and_anomalies")

        # STEP 4, 5, 6, 7: Pass predictions to Decision Engine -> impact, interventions, ranking
        decision_pending = False
        try:
            alerts, dec_is_mock, dec_source = decision_service.evaluate_disruptions(
                predictions, snapshot, allow_mock=use_mock
            )
            is_mock = is_mock or dec_is_mock
            steps_completed.append("4_5_6_7_decision_impact_and_interventions")
        except NotImplementedError:
            if require_decision or use_mock:
                raise
            decision_pending = True
            dec_source = "decision_engine_pending"
            alerts = self._build_decision_pending_alerts(predictions, snapshot)
            steps_completed.append("4_5_6_7_decision_engine_pending")

        # Ensure every alert carries a deterministic per-episode identity before DB upsert/LLM
        scenario_epochs: dict[str, int] = {}
        if persist:
            init_db(settings.database_path)
            with get_session(settings.database_path) as session:
                scenario_epochs = get_latest_scenario_epochs_by_entity(session)
        alerts = self._assign_episode_alert_ids(alerts, scenario_epochs)

        # STEP 8: Generate AI natural-language recommendation only when explicitly requested
        enriched_alerts: list[DisruptionAlert] = []
        rec_sources: dict[str, str] = {}
        if decision_pending:
            enriched_alerts = list(alerts)
            steps_completed.append("8_ai_recommendations_pending_decision_engine")
        elif not generate_recommendations:
            enriched_alerts = list(alerts)
            steps_completed.append("8_ai_recommendations_deferred")
        else:
            for idx, alert in enumerate(alerts):
                should_explain = (
                    idx == 0
                    or alert.prediction.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH)
                )
                if should_explain and alert.recommendation is None:
                    try:
                        rec, rec_is_mock, rec_source = ai_service.generate_recommendation(
                            alert.prediction,
                            alert.business_impact,
                            alert.interventions,
                            allow_mock=use_mock,
                        )
                        is_mock = is_mock or rec_is_mock
                        rec_sources[alert.alert_id] = rec_source
                        alert = alert.model_copy(update={"recommendation": rec})
                    except NotImplementedError:
                        # Live ML/Decision succeeded while optional LLM is unimplemented
                        pass
                enriched_alerts.append(alert)
            steps_completed.append("8_ai_recommendations_generated")

        # STEP 9: Persist snapshot and alerts to SQLite
        if persist:
            init_db(settings.database_path)
            with get_session(settings.database_path) as session:
                save_snapshot_record(session, snapshot)
                enriched_alerts = upsert_alert_records(
                    session, enriched_alerts, preserve_existing_status=True
                )
        steps_completed.append("9_persisted_to_sqlite")

        # STEP 10: Compute KPIs and return structured workflow output
        kpis = compute_kpis(snapshot, enriched_alerts)
        steps_completed.append("10_response_ready")

        if is_mock:
            resolved_source = "mock_scaffold_data"
        elif decision_pending:
            resolved_source = "live_data_and_ai_decision_pending"
        else:
            resolved_source = "live_pipeline"

        return WorkflowResponse(
            is_mock=is_mock,
            data_source=resolved_source,
            snapshot=snapshot,
            kpis=kpis,
            alerts=enriched_alerts,
            executed_at=datetime.now(timezone.utc),
            steps_completed=steps_completed,
            metadata={
                "data_source_detail": data_source,
                "ai_source_detail": ai_source,
                "decision_source_detail": dec_source,
                "decision_engine_pending": decision_pending,
                "recommendation_sources": rec_sources,
            },
        )

    @staticmethod
    def _assign_episode_alert_ids(
        alerts: list[DisruptionAlert],
        scenario_epochs: dict[str, int],
    ) -> list[DisruptionAlert]:
        """Assign deterministic alert IDs scoped by entity scenario epoch.

        Prevents newly injected scenario disruptions from colliding with and
        inheriting APPROVED status from prior alerts on the same entity, while
        keeping passive polling idempotent within the same incident episode.
        """
        counts: dict[tuple[str, str], int] = {}
        keyed: list[DisruptionAlert] = []
        for alert in alerts:
            pred = alert.prediction
            pair = (pred.entity_id, pred.disruption_type.value)
            occ = counts.get(pair, 0) + 1
            counts[pair] = occ
            epoch = scenario_epochs.get(pred.entity_id, 0)
            epoch_segment = f"-S{epoch:02d}" if epoch > 0 else ""
            alert_id = (
                f"ALT-{pred.entity_id}-{pred.disruption_type.value[:3].upper()}"
                f"{epoch_segment}-{occ:02d}"
            )
            if alert.alert_id != alert_id:
                alert = alert.model_copy(update={"alert_id": alert_id})
            keyed.append(alert)
        return keyed

    @staticmethod
    def _build_decision_pending_alerts(
        predictions: list, snapshot: PlantSnapshot
    ) -> list[DisruptionAlert]:
        """Wrap real AI predictions into DisruptionAlerts without fabricating Decision outputs."""
        risk_rank = {
            RiskLevel.CRITICAL: 4,
            RiskLevel.HIGH: 3,
            RiskLevel.MEDIUM: 2,
            RiskLevel.LOW: 1,
        }
        now = snapshot.timestamp or datetime.now(timezone.utc)
        empty_impact = BusinessImpact(
            affected_production_lines=[],
            affected_customer_orders=[],
            estimated_downtime_hours=0.0,
            estimated_units_lost=0.0,
            estimated_financial_loss=0.0,
            expected_financial_loss=None,
        )
        sorted_preds = sorted(
            predictions,
            key=lambda p: (
                risk_rank.get(p.risk_level, 0),
                p.probability if p.probability is not None else -1.0,
            ),
            reverse=True,
        )
        counts: dict[tuple[str, str], int] = {}
        alerts: list[DisruptionAlert] = []
        for pred in sorted_preds:
            pair = (pred.entity_id, pred.disruption_type.value)
            occ = counts.get(pair, 0) + 1
            counts[pair] = occ
            alerts.append(
                DisruptionAlert(
                    alert_id=f"ALT-{pred.entity_id}-{pred.disruption_type.value[:3].upper()}-{occ:02d}",
                    prediction=pred,
                    business_impact=empty_impact.model_copy(),
                    interventions=[],
                    recommendation=None,
                    status=AlertStatus.OPEN,
                    created_at=now,
                )
            )
        return alerts

    def get_dashboard(self) -> DashboardResponse:
        """Build DashboardResponse cleanly without triggering blocking LLM calls during polling."""
        wf = self.run_end_to_end_workflow(
            require_decision=False,
            generate_recommendations=False,
        )
        return DashboardResponse(
            is_mock=wf.is_mock,
            data_source=wf.data_source,
            kpis=wf.kpis,
            snapshot=wf.snapshot,
            top_alerts=wf.alerts,
        )

    def get_machines(self) -> tuple[list, bool, str]:
        """Return latest machine readings from Data Service."""
        machines, is_mock, source = data_service.get_machines()
        label = "mock_scaffold_data" if is_mock else source
        return machines, is_mock, label

    def get_alerts(self) -> tuple[list[DisruptionAlert], bool, str]:
        """Run deterministic pipeline and return DisruptionAlerts without blocking on NVIDIA."""
        wf = self.run_end_to_end_workflow(
            require_decision=False,
            generate_recommendations=False,
        )
        return wf.alerts, wf.is_mock, wf.data_source

    def get_alert_impact(self, alert_id: str) -> AlertImpactResponse | None:
        """Lookup or recompute cascading impact and dependency path for an alert."""
        settings = get_settings()
        init_db(settings.database_path)
        with get_session(settings.database_path) as session:
            alert = get_alert_record(session, alert_id)
            snapshot = get_latest_snapshot_record(session)

        if alert is None:
            wf = self.run_end_to_end_workflow(require_decision=False)
            alert = next((a for a in wf.alerts if a.alert_id == alert_id), None)
            snapshot = wf.snapshot

        if alert is None:
            return None

        if snapshot is None:
            snapshot, _, _ = data_service.get_snapshot()

        impact, path, is_mock, _ = decision_service.calculate_impact(
            alert.prediction, snapshot
        )
        return AlertImpactResponse(
            is_mock=is_mock or settings.use_mock_data,
            data_source="mock_scaffold_data"
            if (is_mock or settings.use_mock_data)
            else "decision_engine",
            alert_id=alert_id,
            business_impact=impact,
            dependency_path=path,
        )

    def inject_scenario(
        self,
        scenario_type: ScenarioType,
        entity_id: str,
        severity: float = 0.85,
        request_id: str | None = None,
    ) -> ScenarioResponse:
        """Inject disruption scenario and run deterministic AI + Decision analysis quickly.

        NVIDIA recommendations are generated asynchronously/independently via ``POST /api/recommend``
        so scenario injection remains fast and decoupled from external LLM latency. Supplying
        ``request_id`` prevents duplicate scenario injection if a client times out after the
        backend has already processed the request.
        """
        settings = get_settings()
        normalized_req_id = request_id.strip() if request_id else ""
        cache_key = (
            (str(Path(settings.database_path).resolve()), normalized_req_id)
            if normalized_req_id
            else None
        )

        with self._scenario_lock:
            if cache_key is not None and cache_key in self._scenario_idempotency:
                self._scenario_idempotency.move_to_end(cache_key)
                return self._scenario_idempotency[cache_key]

            init_db(settings.database_path)
            with get_session(settings.database_path) as session:
                record_scenario_event(session, scenario_type.value, entity_id, severity)

            snapshot, is_mock, _ = data_service.inject_scenario(
                scenario_type=scenario_type,
                entity_id=entity_id,
                severity=severity,
            )
            wf = self.run_end_to_end_workflow(
                allow_mock=is_mock,
                snapshot_override=snapshot,
                persist=True,
                require_decision=False,
                generate_recommendations=False,
            )
            response = ScenarioResponse(
                is_mock=wf.is_mock,
                data_source=wf.data_source,
                scenario_type=scenario_type,
                entity_id=entity_id,
                message=(
                    f"{'Mock ' if wf.is_mock else ''}Scenario '{scenario_type.value}' "
                    f"injected for '{entity_id}'."
                ),
                snapshot=wf.snapshot,
                generated_alerts=wf.alerts,
            )
            if cache_key is not None:
                self._scenario_idempotency[cache_key] = response
                self._scenario_idempotency.move_to_end(cache_key)
                while (
                    len(self._scenario_idempotency)
                    > self._MAX_SCENARIO_IDEMPOTENCY_ENTRIES
                ):
                    self._scenario_idempotency.popitem(last=False)
            return response

    def simulate_what_if(
        self,
        alert_id: str,
        intervention_ids: list[str] | None = None,
    ) -> SimulateResponse | None:
        """Run what-if intervention simulation for a specific alert."""
        settings = get_settings()
        init_db(settings.database_path)
        with get_session(settings.database_path) as session:
            alert = get_alert_record(session, alert_id)
            snapshot = get_latest_snapshot_record(session)

        if alert is None:
            wf = self.run_end_to_end_workflow(require_decision=False)
            alert = next((a for a in wf.alerts if a.alert_id == alert_id), None)
            snapshot = wf.snapshot

        if alert is None:
            return None

        if snapshot is None:
            snapshot, _, _ = data_service.get_snapshot()

        interventions, is_mock, _ = decision_service.simulate_interventions(
            alert.prediction,
            alert.business_impact,
            snapshot,
        )
        if intervention_ids:
            allowed = set(intervention_ids)
            interventions = [i for i in interventions if i.intervention_id in allowed]

        best = select_best_intervention(interventions)
        baseline = (
            alert.business_impact.expected_financial_loss
            if alert.business_impact.expected_financial_loss is not None
            else alert.business_impact.estimated_financial_loss
        )
        return SimulateResponse(
            is_mock=is_mock or settings.use_mock_data,
            data_source="mock_scaffold_data"
            if (is_mock or settings.use_mock_data)
            else "decision_engine",
            alert_id=alert_id,
            baseline_expected_loss_inr=baseline,
            interventions=interventions,
            best_intervention_id=best.intervention_id if best else None,
        )

    def recommend_for_alert(self, alert_id: str) -> tuple[AIRecommendation, bool, str] | None:
        """Generate and persist an AIRecommendation for an alert."""
        settings = get_settings()
        init_db(settings.database_path)
        with get_session(settings.database_path) as session:
            alert = get_alert_record(session, alert_id)

        if alert is None:
            wf = self.run_end_to_end_workflow()
            alert = next((a for a in wf.alerts if a.alert_id == alert_id), None)

        if alert is None:
            return None

        interventions = alert.interventions
        if not interventions:
            sim = self.simulate_what_if(alert_id)
            interventions = sim.interventions if sim else []

        rec, is_mock, rec_source = ai_service.generate_recommendation(
            alert.prediction,
            alert.business_impact,
            interventions,
        )
        with get_session(settings.database_path) as session:
            update_alert_recommendation(session, alert_id, rec)

        resolved_source = (
            "mock_scaffold_data" if (is_mock or settings.use_mock_data) else rec_source
        )
        return (
            rec,
            is_mock or settings.use_mock_data,
            resolved_source,
        )

    def approve_intervention(
        self,
        alert_id: str,
        intervention_id: str,
        approved_by: str,
        notes: str | None = None,
    ) -> ApproveInterventionResponse | None:
        """Approve an intervention in simulated state and persist audit + status in SQLite."""
        normalized_alert_id = alert_id.strip()
        normalized_intervention_id = intervention_id.strip()
        if not normalized_alert_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="alert_id must not be blank.",
            )
        if not can_approve_intervention_id(normalized_intervention_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"'{HUMAN_REVIEW_INTERVENTION_ID}' or empty intervention IDs cannot be approved "
                    "or executed as an automated intervention; manual operational review is required."
                ),
            )

        settings = get_settings()
        init_db(settings.database_path)
        approved_at = datetime.now(timezone.utc)

        with get_session(settings.database_path) as session:
            alert = get_alert_record(session, normalized_alert_id)
            snapshot = get_latest_snapshot_record(session)
            if alert is None:
                # Ensure current alerts are seeded in SQLite before lookup
                wf = self.run_end_to_end_workflow(require_decision=False)
                alert = next(
                    (a for a in wf.alerts if a.alert_id == normalized_alert_id), None
                )
                snapshot = wf.snapshot

            if alert is None:
                return None

            if alert.status in (
                AlertStatus.APPROVED,
                AlertStatus.RESOLVED,
                AlertStatus.DISMISSED,
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Alert '{normalized_alert_id}' is '{alert.status.value}' and cannot be approved."
                    ),
                )

            candidate_interventions = list(alert.interventions)
            if not candidate_interventions:
                if snapshot is None:
                    snapshot, _, _ = data_service.get_snapshot()
                candidate_interventions, _, _ = decision_service.simulate_interventions(
                    alert.prediction,
                    alert.business_impact,
                    snapshot,
                )

            matched = next(
                (
                    item
                    for item in candidate_interventions
                    if item.intervention_id == normalized_intervention_id
                ),
                None,
            )
            if matched is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Intervention '{normalized_intervention_id}' is not valid for alert "
                        f"'{normalized_alert_id}'."
                    ),
                )
            if not matched.feasible:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Intervention '{normalized_intervention_id}' is infeasible "
                        f"({matched.feasibility_reason}) and cannot be approved."
                    ),
                )

            record_intervention_approval(
                session=session,
                alert_id=normalized_alert_id,
                intervention_id=normalized_intervention_id,
                approved_by=approved_by,
                notes=notes,
                approved_at=approved_at,
            )
            update_alert_status(session, normalized_alert_id, AlertStatus.APPROVED)

        if settings.use_mock_data:
            data_service.update_mock_after_approval(alert.prediction.entity_id)

        return ApproveInterventionResponse(
            is_mock=settings.use_mock_data,
            data_source="mock_scaffold_data" if settings.use_mock_data else "live_pipeline",
            alert_id=normalized_alert_id,
            intervention_id=normalized_intervention_id,
            new_status=AlertStatus.APPROVED,
            simulated_only=True,
            message=(
                f"Simulated intervention '{normalized_intervention_id}' approved for alert "
                f"'{normalized_alert_id}'. No real industrial equipment was modified."
            ),
            approved_at=approved_at,
        )

    def get_approval_history(self, alert_id: str | None = None) -> list[dict]:
        """Return persisted intervention approval audit entries from SQLite."""
        settings = get_settings()
        init_db(settings.database_path)
        with get_session(settings.database_path) as session:
            rows = get_intervention_history(session, alert_id=alert_id)
        return [
            {
                "id": r.id,
                "alert_id": r.alert_id,
                "intervention_id": r.intervention_id,
                "approved_by": r.approved_by,
                "notes": r.notes,
                "simulated_only": bool(r.simulated_only),
                "approved_at": r.approved_at,
            }
            for r in rows
        ]


integration_service = IntegrationService()
