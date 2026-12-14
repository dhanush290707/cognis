# Cognis — AI/ML Engine Documentation

Owned by: **Member 1 — AI/ML Engine** (`ai_engine/`).

---

## 1. Architecture Overview

The AI/ML engine combines supervised failure prediction, unsupervised anomaly detection, deterministic operational risk rules, and grounded generative AI explanations behind `shared/schemas.py` contracts:

```text
PlantSnapshot (+ optional causal historical_readings / historical_quality)
   │
   ├──► ai_engine/features.py          (15 causal features; right-closed 15m/30m trailing windows)
   │       ├──► ai_engine/predict.py   (RandomForestClassifier -> synthetic probability estimate)
   │       └──► ai_engine/anomaly.py   (IsolationForest -> raw decision_function anomaly score)
   │
   ├──► ai_engine/operational_risks.py (Deterministic material, workforce, quality rules; prob=None)
   │
   └──► ai_engine/pipeline.py          (Consolidates RF+IF per machine + operational risks -> list[PredictionResult])

Decision Engine (Member 3) supplies BusinessImpact + list[Intervention]
   │
   └──► ai_engine/llm.py               (NVIDIA Nemotron JSON + grounding checks + deterministic fallback -> AIRecommendation)
```

---

## 2. Training Commands & Model Artifacts

### Training CLI (from `Cognis/` root)

```bash
python -m ai_engine.train
# Optional custom dataset / output directory:
python -m ai_engine.train --dataset data_engine/datasets/machine_history.csv --models-dir ai_engine/models
```

### Persisted Artifacts (`ai_engine/models/`)

- `ai_engine/models/failure_predictor.joblib` — CPU-compatible `RandomForestClassifier` (`n_estimators=100`, `max_depth=12`, `min_samples_leaf=3`, `class_weight="balanced"`, `random_state=42`).
- `ai_engine/models/anomaly_detector.joblib` — CPU-compatible `IsolationForest` (`n_estimators=100`, `contamination=0.05`, `random_state=42`) fitted exclusively on normal running training rows (excluding precursors `failure_within_60min == 1` and repair/cooldown rows with `vibration_mm_s < 0.75` or `temperature_c < 58.0`).
- `ai_engine/models/metadata.json` — Feature ordering (`15` features), validation-selected threshold (`0.35`), split/purge sizes, class distributions, validation & test metrics, and `scikit-learn` version (`1.10.0`).

---

## 3. Environment Variables

| Variable | Required | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `NVIDIA_API_KEY` | Optional (falls back deterministically if unset) | `""` | NVIDIA NIM API credential (never logged or returned) |
| `NVIDIA_BASE_URL` | Optional | `https://integrate.api.nvidia.com/v1` | OpenAI-compatible NVIDIA API base URL |
| `NVIDIA_MODEL` | Optional | `nvidia/nemotron-3.5-lightning-30b-a3b` | Chat completion model ID |
| `NVIDIA_TIMEOUT_SECONDS` | Optional | `20.0` | Per-request timeout (with max 1 transient retry) |

---

## 4. Public Function Signatures

- **Feature Engineering (`ai_engine/features.py`):**
  - `validate_input_columns(df: pd.DataFrame) -> None`
  - `machine_readings_to_dataframe(readings: Sequence[MachineReading]) -> pd.DataFrame`
  - `engineer_features(df: pd.DataFrame, *, preserve_row_order: bool = False) -> pd.DataFrame`
  - `extract_feature_matrix(df: pd.DataFrame, *, already_engineered: bool = False) -> pd.DataFrame`
- **Training (`ai_engine/train.py`):**
  - `train_models(dataset_path: str | Path | None = None, *, models_dir: str | Path | None = None, rf_config: dict | None = None, if_config: dict | None = None) -> dict[str, Any]`
- **Model Loader (`ai_engine/model_loader.py`):**
  - `load_models(models_dir: str | Path | None = None, *, force_reload: bool = False) -> LoadedModelBundle`
  - `clear_model_cache() -> None`
- **Inference & Risks:**
  - `ai_engine.predict.predict_disruptions(snapshot, historical_readings=None, *, models_dir=None, risk_policy=DEFAULT_RISK_POLICY) -> list[PredictionResult]`
  - `ai_engine.anomaly.detect_anomalies(snapshot, historical_readings=None, *, models_dir=None, risk_policy=DEFAULT_RISK_POLICY) -> list[PredictionResult]`
  - `ai_engine.operational_risks.detect_material_shortages(inventory, timestamp, *, policy=DEFAULT_RISK_POLICY, include_low_risk=False) -> list[PredictionResult]`
  - `ai_engine.operational_risks.detect_workforce_shortages(workforce, timestamp, *, policy=DEFAULT_RISK_POLICY, include_low_risk=False) -> list[PredictionResult]`
  - `ai_engine.operational_risks.detect_quality_deviations(quality, historical_quality=None, *, policy=DEFAULT_RISK_POLICY, include_low_risk=False) -> list[PredictionResult]`
  - `ai_engine.operational_risks.detect_operational_risks(snapshot, *, historical_quality=None, policy=DEFAULT_RISK_POLICY, include_low_risk=False) -> list[PredictionResult]`
  - `ai_engine.pipeline.predict_disruptions(snapshot, historical_readings=None, *, historical_quality=None, repository=None, models_dir=None, risk_policy=DEFAULT_RISK_POLICY, include_all_machines=False) -> list[PredictionResult]`
  - `ai_engine.pipeline.run_pipeline_with_diagnostics(...) -> PipelineExecutionResult`
  - `ai_engine.pipeline.run_ai_pipeline(snapshot, historical_readings=None, *, historical_quality=None, models_dir=None) -> list[PredictionResult]`
- **Recommendations (`ai_engine/llm.py`):**
  - `build_recommendation_context(prediction, impact, interventions) -> dict[str, Any]`
  - `build_factual_intervention_comparison(selected, interventions, impact) -> str`
  - `build_deterministic_fallback(prediction, impact, interventions, *, reason=None) -> AIRecommendation`
  - `generate_recommendation(prediction, impact, interventions, *, use_cache=True, config=None) -> AIRecommendation`
  - `generate_recommendation_with_diagnostics(...) -> RecommendationResult`
  - `can_approve_intervention_id(intervention_id: str) -> bool`
  - `clear_llm_caches() -> None`

---

## 5. Historical Telemetry Requirements & Output Semantics

- **Historical Telemetry:** Passing at least `30` minutes of trailing per-machine readings (`6` samples at 5-minute cadence) enables accurate `*_mean_15m`, `*_mean_30m`, `*_std_30m`, and `*_trend_30m` slope features. Any historical rows with `timestamp > snapshot_machine_timestamp` are strictly discarded to prevent future leakage. When history is missing or `< 2` samples exist in `(t - 30m, t]`, volatility and slope default to `0.0` and `contributing_factors` explicitly records insufficient history.
- **Output Type Distinction:**
  - **ML Failure Score (`probability`):** Estimated probability from `RandomForestClassifier.predict_proba` trained on synthetic data—NOT a calibrated real-world probability.
  - **Anomaly Score (`anomaly_score`):** Raw `IsolationForest.decision_function` output (negative = outlier relative to normal running baseline). Never treated as a probability.
  - **Operational Risk (`material_shortage`, `workforce_shortage`, `quality_deviation`):** Deterministic threshold/runway calculations with `probability=None` and `anomaly_score=None`.
  - **LLM Explanation (`AIRecommendation`):** Contextual summary and plausible/unverified root-cause hypotheses; INR numbers, feasibility, urgency, and department mappings remain authoritatively controlled by code.

---

## 6. Risk Severity Classification (`ai_engine/risk_config.py`)

- **Machine Failure (RF):** `< 0.35` (`LOW`, inactive) · `[0.35, 0.55)` (`MEDIUM`) · `[0.55, 0.75)` (`HIGH`) · `>= 0.75` (`CRITICAL`).
- **Machine Anomaly (IF):** `>= 0.0` (`LOW`) · `[-0.08, 0.0)` (`MEDIUM`) · `[-0.16, -0.08)` (`HIGH`) · `< -0.16` (`CRITICAL`).
- **Material Shortage:** `CRITICAL` if depleted (`<= 0`) or exhaustion `<= 1.0h` before replenishment ETA; `HIGH` if exhaustion `<= 3.0h` before ETA; `MEDIUM` if supply gap `> 0` or below minimum stock while awaiting restock.
- **Workforce Shortage:** Capacity reduction `>= 40%` or `0` available (`CRITICAL`) · `[20%, 40%)` (`HIGH`) · `(0%, 20%)` (`MEDIUM`).
- **Quality Deviation:** Defect rate `<= 3%` (`LOW`) · `(3%, 5%]` (`MEDIUM`) · `(5%, 8%]` (`HIGH`) · `> 8%` (`CRITICAL`).

---

## 7. Recommendation Grounding, Fallback & Caching (`ai_engine/llm.py`)

- `build_recommendation_context` supplies `intervention_summary` (`total_intervention_count`, `feasible_intervention_count`, `feasible_intervention_ids`, `infeasible_intervention_ids`, `lowest_total_cost_feasible_id`, and `decision_engine_ranking`) plus `authoritative_risk_severity` and `authoritative_department`.
- Validation rejects missing/infeasible `recommended_intervention_id`, `"only feasible"` claims when `feasible_intervention_count > 1`, and execution-completed hallucinations.
- `urgency` and `suggested_department` are enforced deterministically from `prediction.risk_level` and `prediction.disruption_type`, and `reasoning` always embeds `build_factual_intervention_comparison(...)`.
- **Fallback triggers:** Missing `NVIDIA_API_KEY`, API timeout (after 1 retry), API error, malformed JSON, schema validation error, grounding violation, or zero feasible interventions (`HUMAN_REVIEW_REQUIRED`, which `can_approve_intervention_id()` rejects from approval/execution).
- **Caching:** Fingerprints all prediction, impact, intervention, and model config fields (`256` max entries, `300s` TTL). Transient API errors and validation failures are **not** cached.

---

## 8. Synthetic Dataset Evaluation Metrics (`data_engine/datasets/machine_history.csv`)

Chronological `70% / 15% / 15%` split with `60`-minute boundary purge gaps (`5,292` train / `1,080` validation / `972` test / `216` purged; `4.92%` overall positive rate):

| Partition | Threshold | Precision | Recall | F1 | Balanced Acc | ROC-AUC | PR-AUC | Confusion Matrix `[[TN, FP], [FN, TP]]` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Validation** | `0.35` | `0.8493` | `0.9688` | `0.9051` | `0.9790` | `0.9944` | `0.8590` | `[[1005, 11], [2, 62]]` |
| **Test** | `0.35` | `0.7333` | `0.9167` | `0.8148` | `0.9497` | `0.9946` | `0.8630` | `[[908, 16], [4, 44]]` |

Isolation Forest test raw decision score mean: `+0.1182` (normal) vs `-0.0997` (precursors), `11.21%` flagged rate.

---

## 9. Known Limitations & Backend Integration Readiness

### Limitations
1. Trained and evaluated on synthetic telemetry (`machine_history.csv`), not real industrial sensor data.
2. `predict_proba` scores are uncalibrated synthetic model estimates.
3. Schema validation alone does not guarantee LLM factual accuracy; programmatic grounding checks and deterministic comparisons remain mandatory.

### Integration Status & Unresolved Dependencies
- **AI Engine (`ai_engine/`):** **Ready.**
- **Data Engine (`data_engine/`):** `generate_training_data()` is implemented; `simulator.py` (`get_plant_snapshot`, `inject_scenario`) and `repository.py` (`OperationalRepository.save_snapshot`, `get_latest_snapshot`) currently raise `NotImplementedError`. `OperationalRepository` does not yet define `get_machine_history()` or `get_quality_history()`.
- **Decision Engine (`decision_engine/`):** All 5 modules (`dependency_graph.py`, `impact.py`, `risk.py`, `what_if.py`, `pipeline.py`) currently raise `NotImplementedError`.
- **Backend (`backend/`):** `analyze_plant` in `backend/services/orchestrator.py` currently raises `NotImplementedError`. Also ensure `POST /api/alerts/{alert_id}/approve` checks `ai_engine.llm.can_approve_intervention_id(payload.intervention_id)` to reject `HUMAN_REVIEW_REQUIRED`.

### Reference Integration Snippet for Member 4 (`backend/services/orchestrator.py`)

Once Members 2 and 3 implement their documented contracts:

```python
from datetime import datetime, timezone
from ai_engine.llm import generate_recommendation
from ai_engine.pipeline import predict_disruptions
from data_engine.simulator import get_plant_snapshot
from decision_engine.impact import calculate_business_impact
from decision_engine.risk import prioritize_alerts
from decision_engine.what_if import simulate_interventions
from shared.enums import AlertStatus, RiskLevel
from shared.schemas import DisruptionAlert, PlantSnapshot

def analyze_plant(
    snapshot: PlantSnapshot | None = None,
    historical_readings=None,
    historical_quality=None,
) -> list[DisruptionAlert]:
    current_snapshot = snapshot or get_plant_snapshot()
    predictions = predict_disruptions(
        current_snapshot,
        historical_readings=historical_readings,
        historical_quality=historical_quality,
    )

    alerts: list[DisruptionAlert] = []
    for idx, pred in enumerate(predictions, start=1):
        impact = calculate_business_impact(pred, current_snapshot)
        interventions = simulate_interventions(pred, impact, current_snapshot)
        recommendation = (
            generate_recommendation(pred, impact, interventions)
            if pred.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            else None
        )
        alerts.append(
            DisruptionAlert(
                alert_id=f"ALT-{pred.entity_id}-{idx}",
                prediction=pred,
                business_impact=impact,
                interventions=interventions,
                recommendation=recommendation,
                status=AlertStatus.OPEN,
                created_at=datetime.now(timezone.utc),
            )
        )
    return prioritize_alerts(alerts)
```
