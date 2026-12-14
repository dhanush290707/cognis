"""Decision Engine adapter service (Member 3 integration boundary).

Connects to ``decision_engine`` modules (``dependency_graph``, ``impact``,
``what_if``, ``risk``, ``pipeline``) when implemented. In mock mode
(``USE_MOCK_DATA=true``), provides a NetworkX-backed dependency, business impact,
what-if intervention comparison, and risk prioritization adapter.
"""

from datetime import datetime, timezone
from typing import Any

import networkx as nx

from backend.config import get_settings
from shared.enums import AlertStatus, DisruptionType, RiskLevel
from shared.schemas import (
    BusinessImpact,
    DisruptionAlert,
    Intervention,
    PlantSnapshot,
    PredictionResult,
)

MOCK_ADAPTER_SOURCE = "mock_adapter"

try:
    from decision_engine.dependency_graph import (
        build_dependency_graph as _real_build_dependency_graph,
    )
    from decision_engine.impact import (
        calculate_business_impact as _real_calculate_business_impact,
    )
    from decision_engine.pipeline import (
        evaluate_disruptions as _real_evaluate_disruptions,
    )
    from decision_engine.risk import prioritize_alerts as _real_prioritize_alerts
    from decision_engine.what_if import (
        simulate_interventions as _real_simulate_interventions,
    )

    _DECISION_ENGINE_IMPORTED = True
except ImportError:
    _real_build_dependency_graph = None
    _real_calculate_business_impact = None
    _real_evaluate_disruptions = None
    _real_prioritize_alerts = None
    _real_simulate_interventions = None
    _DECISION_ENGINE_IMPORTED = False


class DecisionService:
    """Adapter around Member 3's Decision Engine."""

    def build_graph(self, snapshot: PlantSnapshot, allow_mock: bool | None = None) -> nx.DiGraph:
        """Build the plant dependency graph using Decision Engine or NetworkX adapter."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock
        if _DECISION_ENGINE_IMPORTED and _real_build_dependency_graph is not None:
            try:
                return _real_build_dependency_graph(snapshot)
            except NotImplementedError:
                if not use_mock:
                    raise
        if not use_mock:
            raise NotImplementedError(
                "Decision Engine (decision_engine.dependency_graph.build_dependency_graph) is not yet implemented."
            )
        return self._build_mock_graph(snapshot)

    def calculate_impact(
        self,
        prediction: PredictionResult,
        snapshot: PlantSnapshot,
        allow_mock: bool | None = None,
    ) -> tuple[BusinessImpact, list[str], bool, str]:
        """Compute BusinessImpact and cascading dependency path for a prediction."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock
        if _DECISION_ENGINE_IMPORTED and _real_calculate_business_impact is not None:
            try:
                impact = _real_calculate_business_impact(prediction, snapshot)
                path = self._extract_dependency_path(
                    self.build_graph(snapshot, allow_mock=use_mock), prediction.entity_id
                )
                return impact, path, False, "decision_engine"
            except NotImplementedError:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Decision Engine (decision_engine.impact.calculate_business_impact) is not yet implemented."
            )

        graph = self._build_mock_graph(snapshot)
        impact, path = self._mock_calculate_impact(prediction, snapshot, graph)
        return impact, path, True, MOCK_ADAPTER_SOURCE

    def simulate_interventions(
        self,
        prediction: PredictionResult,
        impact: BusinessImpact,
        snapshot: PlantSnapshot,
        allow_mock: bool | None = None,
    ) -> tuple[list[Intervention], bool, str]:
        """Generate and compare feasible preventive interventions."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock
        if _DECISION_ENGINE_IMPORTED and _real_simulate_interventions is not None:
            try:
                options = _real_simulate_interventions(prediction, impact, snapshot)
                return options, False, "decision_engine"
            except NotImplementedError:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Decision Engine (decision_engine.what_if.simulate_interventions) is not yet implemented."
            )

        return self._mock_simulate_interventions(prediction, impact, snapshot), True, MOCK_ADAPTER_SOURCE

    def evaluate_disruptions(
        self,
        predictions: list[PredictionResult],
        snapshot: PlantSnapshot,
        allow_mock: bool | None = None,
    ) -> tuple[list[DisruptionAlert], bool, str]:
        """Convert PredictionResults into prioritized DisruptionAlert objects."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock

        if _DECISION_ENGINE_IMPORTED and _real_evaluate_disruptions is not None:
            try:
                alerts = _real_evaluate_disruptions(predictions, snapshot)
                return alerts, False, "decision_engine"
            except NotImplementedError:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Decision Engine (decision_engine.pipeline.evaluate_disruptions) is not yet implemented."
            )

        graph = self._build_mock_graph(snapshot)
        now = snapshot.timestamp or datetime.now(timezone.utc)
        alerts: list[DisruptionAlert] = []
        occurrence_counts: dict[tuple[str, str], int] = {}
        for pred in predictions:
            key = (pred.entity_id, pred.disruption_type.value)
            occ = occurrence_counts.get(key, 0) + 1
            occurrence_counts[key] = occ
            impact, _ = self._mock_calculate_impact(pred, snapshot, graph)
            interventions = self._mock_simulate_interventions(pred, impact, snapshot)
            alert_id = f"ALT-{pred.entity_id}-{pred.disruption_type.value[:3].upper()}-{occ:02d}"
            alerts.append(
                DisruptionAlert(
                    alert_id=alert_id,
                    prediction=pred,
                    business_impact=impact,
                    interventions=interventions,
                    recommendation=None,
                    status=AlertStatus.OPEN,
                    created_at=now,
                )
            )

        prioritized = self.prioritize_alerts(alerts, allow_mock=True)
        return prioritized, True, MOCK_ADAPTER_SOURCE

    def prioritize_alerts(
        self,
        alerts: list[DisruptionAlert],
        allow_mock: bool | None = None,
    ) -> list[DisruptionAlert]:
        """Rank DisruptionAlert objects by expected loss and urgency."""
        use_mock = get_settings().use_mock_data if allow_mock is None else allow_mock
        if _DECISION_ENGINE_IMPORTED and _real_prioritize_alerts is not None:
            try:
                return _real_prioritize_alerts(alerts)
            except NotImplementedError:
                if not use_mock:
                    raise

        if not use_mock:
            raise NotImplementedError(
                "Decision Engine (decision_engine.risk.prioritize_alerts) is not yet implemented."
            )

        risk_rank = {
            RiskLevel.CRITICAL: 4,
            RiskLevel.HIGH: 3,
            RiskLevel.MEDIUM: 2,
            RiskLevel.LOW: 1,
        }
        return sorted(
            alerts,
            key=lambda a: (
                a.business_impact.expected_financial_loss
                if a.business_impact.expected_financial_loss is not None
                else a.business_impact.estimated_financial_loss,
                risk_rank.get(a.prediction.risk_level, 0),
            ),
            reverse=True,
        )

    @staticmethod
    def _build_mock_graph(snapshot: PlantSnapshot) -> nx.DiGraph:
        """Construct a NetworkX dependency graph linking entities -> lines -> downstream lines -> orders."""
        graph = nx.DiGraph()

        for line in snapshot.production_lines:
            graph.add_node(line.production_line_id, kind="line")

        # Downstream assembly dependency: LINE-A and LINE-B feed LINE-C when present
        line_ids = {line.production_line_id for line in snapshot.production_lines}
        if "LINE-A" in line_ids and "LINE-C" in line_ids:
            graph.add_edge("LINE-A", "LINE-C")
        if "LINE-B" in line_ids and "LINE-C" in line_ids:
            graph.add_edge("LINE-B", "LINE-C")

        for machine in snapshot.machine_readings:
            graph.add_node(machine.machine_id, kind="machine")
            graph.add_edge(machine.machine_id, machine.production_line_id)

        for inv in snapshot.inventory:
            graph.add_node(inv.material_id, kind="material")
            graph.add_edge(inv.material_id, inv.production_line_id)

        for wf in snapshot.workforce:
            graph.add_node(wf.shift_id, kind="workforce")
            graph.add_edge(wf.shift_id, wf.production_line_id)

        for order in snapshot.customer_orders:
            graph.add_node(order.order_id, kind="order")
            graph.add_edge(order.production_line_id, order.order_id)

        return graph

    @staticmethod
    def _extract_dependency_path(graph: nx.DiGraph, entity_id: str) -> list[str]:
        if entity_id not in graph:
            return [entity_id]
        descendants = list(nx.descendants(graph, entity_id))
        lines = sorted(n for n in descendants if graph.nodes[n].get("kind") == "line")
        orders = sorted(n for n in descendants if graph.nodes[n].get("kind") == "order")
        return [entity_id, *lines, *orders]

    def _mock_calculate_impact(
        self,
        prediction: PredictionResult,
        snapshot: PlantSnapshot,
        graph: nx.DiGraph,
    ) -> tuple[BusinessImpact, list[str]]:
        """Calculate cascading downtime, lost units, and INR financial loss using the graph."""
        path = self._extract_dependency_path(graph, prediction.entity_id)
        affected_lines = [n for n in path if n in graph and graph.nodes[n].get("kind") == "line"]
        affected_orders = [n for n in path if n in graph and graph.nodes[n].get("kind") == "order"]

        line_lookup = {l.production_line_id: l for l in snapshot.production_lines}
        order_lookup = {o.order_id: o for o in snapshot.customer_orders}

        base_hours = {
            RiskLevel.CRITICAL: 3.5,
            RiskLevel.HIGH: 2.5,
            RiskLevel.MEDIUM: 1.5,
            RiskLevel.LOW: 0.75,
        }.get(prediction.risk_level, 2.0)

        downtime_cost = sum(
            line_lookup[lid].cost_per_downtime_hour * base_hours
            for lid in affected_lines
            if lid in line_lookup
        )
        # Downstream cascading lines incur 50% secondary propagation factor if >1 line
        if len(affected_lines) > 1:
            primary = affected_lines[0]
            secondary_cost = sum(
                line_lookup[lid].cost_per_downtime_hour * (base_hours * 0.4)
                for lid in affected_lines[1:]
                if lid in line_lookup
            )
            primary_cost = (
                line_lookup[primary].cost_per_downtime_hour * base_hours
                if primary in line_lookup
                else 0.0
            )
            downtime_cost = primary_cost + secondary_cost

        units_lost = sum(
            line_lookup[lid].target_units_per_hour * base_hours * (1.0 if idx == 0 else 0.4)
            for idx, lid in enumerate(affected_lines)
            if lid in line_lookup
        )
        penalty_cost = sum(
            order_lookup[oid].delay_penalty * 0.5
            for oid in affected_orders
            if oid in order_lookup
        )

        estimated_loss = round(max(50000.0, downtime_cost + penalty_cost), 2)
        expected_loss = (
            round(estimated_loss * prediction.probability, 2)
            if prediction.probability is not None
            else None
        )

        impact = BusinessImpact(
            affected_production_lines=affected_lines,
            affected_customer_orders=affected_orders,
            estimated_downtime_hours=round(base_hours, 2),
            estimated_units_lost=round(units_lost, 1),
            estimated_financial_loss=estimated_loss,
            expected_financial_loss=expected_loss,
        )
        return impact, path

    @staticmethod
    def _mock_simulate_interventions(
        prediction: PredictionResult,
        impact: BusinessImpact,
        snapshot: PlantSnapshot,
    ) -> list[Intervention]:
        """Compare preventive maintenance, backup-line allocation, and fallback actions."""
        baseline = (
            impact.expected_financial_loss
            if impact.expected_financial_loss is not None
            else impact.estimated_financial_loss
        )
        entity = prediction.entity_id

        if prediction.disruption_type == DisruptionType.MACHINE_FAILURE:
            pm_cost = 48000.0
            pm_residual = round(baseline * 0.18, 2)
            pm_total = round(pm_cost + pm_residual, 2)
            pm_savings = round(baseline - pm_total, 2)

            backup_cost = 65000.0
            backup_residual = round(baseline * 0.28, 2)
            backup_total = round(backup_cost + backup_residual, 2)
            backup_savings = round(baseline - backup_total, 2)

            throttle_cost = 15000.0
            throttle_residual = round(baseline * 0.55, 2)
            throttle_total = round(throttle_cost + throttle_residual, 2)
            throttle_savings = round(baseline - throttle_total, 2)

            options = [
                Intervention(
                    intervention_id=f"INT-{entity}-PM",
                    title="Preventive Maintenance Swap & Priority Batch Reroute",
                    description=(
                        f"Execute 45-minute preventive bearing/thermal service on {entity} "
                        "and route urgent batch to parallel standby machine."
                    ),
                    intervention_cost=pm_cost,
                    estimated_residual_loss=pm_residual,
                    estimated_total_cost=pm_total,
                    estimated_savings=pm_savings,
                    estimated_delay_minutes=45,
                    feasible=True,
                    feasibility_reason="Maintenance crew and standby spare kit available on current shift.",
                ),
                Intervention(
                    intervention_id=f"INT-{entity}-BACKUP",
                    title="Full Backup-Line Allocation",
                    description=(
                        f"Shift affected production orders away from {entity} to backup line capacity."
                    ),
                    intervention_cost=backup_cost,
                    estimated_residual_loss=backup_residual,
                    estimated_total_cost=backup_total,
                    estimated_savings=backup_savings,
                    estimated_delay_minutes=60,
                    feasible=len(snapshot.production_lines) > 1,
                    feasibility_reason="Secondary line capacity available with changeover setup.",
                ),
                Intervention(
                    intervention_id=f"INT-{entity}-THROTTLE",
                    title="Throttle Feed Rate by 25%",
                    description=f"Reduce speed on {entity} to delay failure until end of shift.",
                    intervention_cost=throttle_cost,
                    estimated_residual_loss=throttle_residual,
                    estimated_total_cost=throttle_total,
                    estimated_savings=throttle_savings,
                    estimated_delay_minutes=95,
                    feasible=True,
                    feasibility_reason="Zero tooling changeover required; extends window with throughput loss.",
                ),
            ]
        elif prediction.disruption_type == DisruptionType.MATERIAL_SHORTAGE:
            exp_cost = 28000.0
            exp_residual = round(baseline * 0.17, 2)
            exp_total = round(exp_cost + exp_residual, 2)
            reseq_cost = 14000.0
            reseq_residual = round(baseline * 0.45, 2)
            reseq_total = round(reseq_cost + reseq_residual, 2)
            options = [
                Intervention(
                    intervention_id=f"INT-{entity}-BUFFER",
                    title="Expedite Regional Buffer Stock Transfer",
                    description=f"Dispatch emergency buffer inventory for {entity} from secondary warehouse.",
                    intervention_cost=exp_cost,
                    estimated_residual_loss=exp_residual,
                    estimated_total_cost=exp_total,
                    estimated_savings=round(baseline - exp_total, 2),
                    estimated_delay_minutes=25,
                    feasible=True,
                    feasibility_reason="Regional safety buffer confirmed in stock.",
                ),
                Intervention(
                    intervention_id=f"INT-{entity}-RESEQ",
                    title="Re-sequence Customer Orders by Margin",
                    description="Prioritize critical orders and defer low-priority batches until replenishment.",
                    intervention_cost=reseq_cost,
                    estimated_residual_loss=reseq_residual,
                    estimated_total_cost=reseq_total,
                    estimated_savings=round(baseline - reseq_total, 2),
                    estimated_delay_minutes=70,
                    feasible=True,
                    feasibility_reason="Schedule adjustment permitted for non-critical orders.",
                ),
            ]
        else:
            mit_cost = 24000.0
            mit_residual = round(baseline * 0.22, 2)
            mit_total = round(mit_cost + mit_residual, 2)
            alt_cost = 40000.0
            alt_residual = round(baseline * 0.35, 2)
            alt_total = round(alt_cost + alt_residual, 2)
            options = [
                Intervention(
                    intervention_id=f"INT-{entity}-REBALANCE",
                    title="Cross-Line Resource Reallocation & Inspection",
                    description=f"Reallocate trained operators and run targeted process calibration for {entity}.",
                    intervention_cost=mit_cost,
                    estimated_residual_loss=mit_residual,
                    estimated_total_cost=mit_total,
                    estimated_savings=round(baseline - mit_total, 2),
                    estimated_delay_minutes=30,
                    feasible=True,
                    feasibility_reason="Cross-trained relief staff available on standby.",
                ),
                Intervention(
                    intervention_id=f"INT-{entity}-OVERTIME",
                    title="Authorize Extended Shift Recovery",
                    description="Schedule overtime recovery block to absorb projected output shortfall.",
                    intervention_cost=alt_cost,
                    estimated_residual_loss=alt_residual,
                    estimated_total_cost=alt_total,
                    estimated_savings=round(baseline - alt_total, 2),
                    estimated_delay_minutes=55,
                    feasible=True,
                    feasibility_reason="Overtime budget authorized for high-priority orders.",
                ),
            ]

        return sorted(
            options,
            key=lambda opt: (opt.feasible, opt.estimated_savings),
            reverse=True,
        )

    def get_module_status(self) -> dict[str, Any]:
        """Report whether the real Decision Engine module is importable."""
        return {
            "imported": _DECISION_ENGINE_IMPORTED,
            "module": "decision_engine.pipeline",
        }


decision_service = DecisionService()
