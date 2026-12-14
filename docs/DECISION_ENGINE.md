# Cognis — Decision Intelligence Engine Documentation

Owned by: **Member 3 — Decision Engine** (`decision_engine/`).

---

## 1. Architecture & Pipeline Flow

The Decision Intelligence Engine translates AI Engine predictions (`list[PredictionResult]`) and the current plant operational state (`PlantSnapshot`) into quantified cascading operational impacts, what-if intervention trade-offs in INR, and deterministically prioritized `DisruptionAlert` records.

```text
PlantSnapshot + list[PredictionResult]
   │
   ▼
decision_engine/dependency_graph.py   (build_dependency_graph -> NetworkX DiGraph)
   │
   ▼
decision_engine/impact.py             (calculate_business_impact -> BusinessImpact in INR)
   │
   ▼
decision_engine/what_if.py            (simulate_interventions -> ranked list[Intervention])
   │
   ▼
decision_engine/risk.py               (prioritize_alerts -> sorted list[DisruptionAlert])
   │
   ▼
decision_engine/pipeline.py           (evaluate_disruptions -> list[DisruptionAlert], recommendation=None)
```

Design guarantees:
- **Zero mutation:** Input `PlantSnapshot`, `PredictionResult`, and `DisruptionAlert` objects are never mutated; hypothetical simulations use `model_copy(deep=True)` or pure calculations.
- **No fabricated probabilities or LLM outputs:** Deterministic operational risks and Isolation Forest anomaly-only predictions always keep `expected_financial_loss = None`. `DisruptionAlert.recommendation` remains `None` until enriched by `ai_engine.llm.generate_recommendation`.
- **Advisory-only interventions:** All `Intervention` objects represent simulated options requiring human approval; no real equipment commands are issued.

---

## 2. Module Responsibilities

| Module | Responsibility |
| :--- | :--- |
| `decision_engine/config.py` | Centralizes `DecisionEngineConfig` (`DEFAULT_DECISION_CONFIG`) for repair/inspection durations, assessment horizons, defect thresholds, scrap/rework costs, and intervention cost/effectiveness assumptions. |
| `decision_engine/dependency_graph.py` | Builds a collision-safe namespaced `networkx.DiGraph` (`machine:`, `material:`, `shift:`, `quality:`, `line:`, `order:`) strictly from `PlantSnapshot` fields, plus traversal and JSON serialization helpers. |
| `decision_engine/impact.py` | Calculates disruption-specific downtime, lost/rejected units, sequential priority-ordered customer order completion times, late delivery penalties, and worst-case / risk-weighted INR loss. |
| `decision_engine/what_if.py` | Generates 4 candidate interventions per disruption category, evaluates feasibility against `PlantSnapshot` capacity/material/workforce constraints, computes costs & unclamped net savings, and ranks deterministically. |
| `decision_engine/risk.py` | Prioritizes `DisruptionAlert` items by risk severity, financial exposure, operational scope, and intervention actionability with stable tie preservation. |
| `decision_engine/pipeline.py` | Orchestrates `calculate_business_impact` → `simulate_interventions` → `prioritize_alerts` into `list[DisruptionAlert]` and provides backend decision summary helpers. |

---

## 3. Public Function Signatures

### `decision_engine/dependency_graph.py`
- `make_node_id(node_type: str, entity_id: str) -> str`
- `build_dependency_graph(snapshot: PlantSnapshot, *, config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG) -> nx.DiGraph`
- `resolve_entity_node(graph: nx.DiGraph, entity_id: str, disruption_type: DisruptionType | None = None) -> str | None`
- `get_downstream_dependencies(graph: nx.DiGraph, entity_id: str, *, disruption_type: DisruptionType | None = None) -> list[str]`
- `get_affected_production_lines(graph: nx.DiGraph, entity_id: str, *, disruption_type: DisruptionType | None = None) -> list[str]`
- `get_affected_customer_orders(graph: nx.DiGraph, entity_id: str, *, disruption_type: DisruptionType | None = None, active_only: bool = False) -> list[str]`
- `get_dependency_path(graph: nx.DiGraph, entity_id: str, *, disruption_type: DisruptionType | None = None, active_orders_only: bool = False) -> list[str]`
- `serialize_dependency_graph(graph: nx.DiGraph) -> dict[str, list[dict[str, Any]]]`

### `decision_engine/impact.py`
- `calculate_business_impact(prediction: PredictionResult, snapshot: PlantSnapshot, *, config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG, graph: nx.DiGraph | None = None) -> BusinessImpact`
- `calculate_business_impact_details(prediction: PredictionResult, snapshot: PlantSnapshot, *, config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG, graph: nx.DiGraph | None = None) -> ImpactAssessment`
- `calculate_portfolio_exposure_inr(alerts: Sequence[DisruptionAlert]) -> float` (overlap-adjusted plant exposure preventing double-counting on shared lines)

### `decision_engine/what_if.py`
- `simulate_interventions(prediction: PredictionResult, impact: BusinessImpact, snapshot: PlantSnapshot, *, config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG, graph: nx.DiGraph | None = None) -> list[Intervention]`
- `rank_interventions(interventions: list[Intervention]) -> list[Intervention]`
- `select_best_intervention(interventions: list[Intervention]) -> Intervention | None`

### `decision_engine/risk.py`
- `compute_alert_priority_key(alert: DisruptionAlert) -> tuple[int, float, float, int, int, int, int, float]`
- `prioritize_alerts(alerts: list[DisruptionAlert]) -> list[DisruptionAlert]`

### `decision_engine/pipeline.py`
- `evaluate_disruptions(predictions: Sequence[PredictionResult], snapshot: PlantSnapshot, *, config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG, created_at: datetime | None = None) -> list[DisruptionAlert]`
- `select_alert_recommended_intervention(alert: DisruptionAlert) -> Intervention | None`
- `summarize_alert_decisions(alerts: Sequence[DisruptionAlert]) -> list[dict[str, Any]]`

---

## 4. Input & Output Schemas (`shared/schemas.py`)

- **Inputs:**
  - `PlantSnapshot` (`machine_readings`, `inventory`, `workforce`, `quality`, `production_lines`, `customer_orders`, `timestamp`)
  - `PredictionResult` (`entity_id`, `disruption_type`, `probability`, `anomaly_score`, `prediction_window_minutes`, `risk_level`, `contributing_factors`, `timestamp`)
- **Outputs:**
  - `BusinessImpact`: `affected_production_lines`, `affected_customer_orders`, `estimated_downtime_hours`, `estimated_units_lost`, `estimated_financial_loss` (INR), `expected_financial_loss` (INR, nullable)
  - `Intervention`: `intervention_id` (deterministic), `title`, `description`, `intervention_cost`, `estimated_residual_loss`, `estimated_total_cost`, `estimated_savings` (unclamped), `estimated_delay_minutes`, `feasible`, `feasibility_reason`
  - `DisruptionAlert`: `alert_id`, `prediction`, `business_impact`, `interventions`, `recommendation` (`None` from Decision Engine), `status` (`AlertStatus.OPEN`), `created_at`

---

## 5. Financial Calculations & Order Scheduling

1. **Sequential Order Queueing (No Capacity Double-Counting):**
   - Active orders (`remaining_quantity > 0`) on each affected line are scheduled sequentially by `OrderPriority` descending (`CRITICAL > HIGH > MEDIUM > LOW`), then `delivery_deadline` ascending, then `order_id`.
   - Baseline completion time uses `line.actual_units_per_hour`; post-disruption completion time integrates piecewise-constant throughput segments.
   - `delay_penalty` is applied **only** when an order was on-time in baseline (`baseline_completion <= delivery_deadline`), crosses `delivery_deadline` post-disruption, and has `delay_penalty > 0`.
2. **INR Loss Components (No Revenue Double-Counting):**
   - $\text{downtime\_cost} = \text{cost\_per\_downtime\_hour} \times \text{equivalent\_downtime\_hours}$
   - $\text{rework\_scrap\_cost} = \text{additional\_rejected\_units} \times \text{scrap\_or\_rework\_cost\_per\_unit\_inr}$ (Quality Deviation only)
   - $\text{order\_penalty\_cost} = \sum \text{delay\_penalty}$ for newly delayed orders
   - $\text{estimated\_financial\_loss} = \text{downtime\_cost} + \text{rework\_scrap\_cost} + \text{order\_penalty\_cost}$
3. **Expected Financial Loss Provenance:**
   - Populated **only** when `disruption_type == MACHINE_FAILURE`, `probability is not None`, and the prediction is not anomaly-only ($\text{expected\_financial\_loss} = \text{probability} \times \text{estimated\_financial\_loss}$). This is a prototype risk-weighted estimate from uncalibrated synthetic ML scores, not an actuarial expectation.
   - Always `None` for Isolation Forest anomaly-only predictions (`probability=None` or `probability < rf_activation_threshold` with `anomaly_score < 0`) and all deterministic operational risks (`material_shortage`, `workforce_shortage`, `quality_deviation`).
4. **Intervention Cost Identities:**
   - $\text{estimated\_total\_cost} = \text{intervention\_cost} + \text{estimated\_residual\_loss}$
   - $\text{estimated\_savings} = \text{baseline\_estimated\_financial\_loss} - \text{estimated\_total\_cost}$ (never clamped at zero; negative savings indicate cost exceeds baseline exposure).

---

## 6. Intervention Ranking & Alert Prioritization Logic

### Intervention Ranking (`what_if.rank_interventions`)
Sorted ascending by:
1. `0 if item.feasible else 1` (feasible options first)
2. `item.estimated_total_cost` (lowest total cost first)
3. `item.estimated_residual_loss` (lowest residual loss first)
4. `item.estimated_delay_minutes` (shortest delay first)
5. `-item.estimated_savings` (highest savings first)
6. `item.intervention_id` (deterministic tie-breaker)

This order matches `ai_engine.llm._rank_interventions_deterministically` so `lowest_total_cost_feasible_id` in LLM recommendation context agrees with `select_best_intervention(interventions)`. Passive/no-action baselines are marked `feasible=False` for `CRITICAL` disruptions (and `HIGH`/`CRITICAL` anomalies) so they are retained for cost comparison without being auto-recommended.

### Alert Prioritization (`risk.prioritize_alerts`)
Sorted ascending by `compute_alert_priority_key(alert)`:
1. `-RISK_SEVERITY_ORDER[risk_level]` (`CRITICAL > HIGH > MEDIUM > LOW`)
2. `-effective_exposure` (`expected_financial_loss` if not `None`, else `estimated_financial_loss`)
3. `-estimated_financial_loss`
4. `prediction_window_minutes` (time until disruption ascending — sooner disruptions rank first)
5. `-len(affected_customer_orders)`
6. `-len(affected_production_lines)`
7. `0 if has_feasible_intervention else 1`
8. `-best_feasible_savings`

Python's stable Timsort preserves input order when all components tie. Portfolio-level KPI totals use `calculate_portfolio_exposure_inr` so multiple overlapping alerts on the same line do not inflate aggregate INR exposure.

---

## 7. Integration Instructions for Member 4 (`backend/services/orchestrator.py`)

Recommended live-mode sequence once Data Engine, AI Engine, Decision Engine, and Backend branches are merged:

```python
from ai_engine.llm import can_approve_intervention_id, generate_recommendation
from ai_engine.pipeline import predict_disruptions as run_ai_predictions
from data_engine.simulator import get_plant_snapshot
from decision_engine.dependency_graph import build_dependency_graph, get_dependency_path
from decision_engine.pipeline import (
    evaluate_disruptions,
    select_alert_recommended_intervention,
)
from shared.enums import RiskLevel
from shared.schemas import DisruptionAlert, PlantSnapshot


def analyze_plant_live(
    snapshot: PlantSnapshot | None = None,
    historical_readings=None,
    historical_quality=None,
    repository=None,
) -> list[DisruptionAlert]:
    # 1. Obtain current PlantSnapshot from Data Engine
    current_snapshot = snapshot or get_plant_snapshot()

    # 2 & 3. Run AI Engine (RF failure probs + IF anomaly scores + deterministic operational risks)
    predictions = run_ai_predictions(
        current_snapshot,
        historical_readings=historical_readings,
        historical_quality=historical_quality,
        repository=repository,
    )

    # 4. Run Decision Engine (impact -> what-if interventions -> alert prioritization)
    alerts = evaluate_disruptions(predictions, current_snapshot)

    # 5. Enrich high-priority alerts with grounded NVIDIA Nemotron / deterministic fallback guidance
    enriched: list[DisruptionAlert] = []
    for idx, alert in enumerate(alerts):
        if idx == 0 or alert.prediction.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH):
            recommendation = generate_recommendation(
                alert.prediction,
                alert.business_impact,
                alert.interventions,
            )
            alert = alert.model_copy(update={"recommendation": recommendation})
        enriched.append(alert)

    # 6. Return prioritized DisruptionAlerts (and inspect select_alert_recommended_intervention(alert))
    return enriched
```

### Important Integration Notes for Backend & Merge Coordination
1. **Dependency Path Lookup:** `decision_engine.dependency_graph` uses namespaced node IDs (`machine:M-A2`, `quality:LINE-B`). Backend `AlertImpactResponse.dependency_path` should call `get_dependency_path(graph, prediction.entity_id, disruption_type=prediction.disruption_type, active_orders_only=True)` rather than checking raw `entity_id in graph`.
2. **Approval Guard:** `POST /api/alerts/{alert_id}/approve` should reject `HUMAN_REVIEW_REQUIRED` via `ai_engine.llm.can_approve_intervention_id(payload.intervention_id)` (or `select_alert_recommended_intervention(alert) is not None` check when auto-approving).
3. **`shared/constants.py` Merge Conflict Prevention:** `origin/feature/ai-engine` and `origin/feature/data-engine` expect `MACHINE_LINE_MAP` and `MACHINE_HISTORY_COLUMNS` in `shared/constants.py`; keep those additions when merging branches.

---

## 8. Known Limitations & Prototype Assumptions

- **Prototype Cost & Duration Parameters:** Repair duration (`3.0h`), anomaly inspection (`0.5h`), shift/quality horizons (`8.0h` / `4.0h`), scrap/rework unit cost (`₹300/unit`), and intervention costs are configurable prototype assumptions in `decision_engine/config.py`, not real vendor quotes.
- **Workforce Capacity Approximation:** Assumes workforce availability ratio approximates production line capacity on assigned shifts.
- **No Cross-Line Dependencies Invented:** `PlantSnapshot` links machines, materials, shifts, quality, and orders to individual production lines; inter-line routing/substitution is not assumed without explicit snapshot support.
- **Integrated Branch Status:** On `integration`, Data Engine (`data_engine/`), AI Engine (`ai_engine/`), Decision Engine (`decision_engine/`), Backend (`backend/`), and Frontend (`frontend/`) are all merged and verified end-to-end in live mode (`USE_MOCK_DATA=false`).
