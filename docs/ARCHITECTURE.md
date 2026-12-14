# PlantPulse AI — Architecture

## 1. Design Goals

PlantPulse AI is structured for a **3-hour, 5-developer hackathon**:

- **Single Python backend process:** FastAPI runs Data, AI, and Decision engines in-process without microservices, Redis, or Celery overhead.
- **Strict shared contracts:** Every Python module imports types from `shared/` (`shared/schemas.py`, `shared/enums.py`, `shared/constants.py`), and `frontend/src/types/` mirrors those exact shapes in TypeScript.
- **Zero circular imports:** Dependency flow is strictly acyclic (`shared` ← engines ← `backend`).
- **CPU-compatible ML:** Scikit-learn models (`RandomForestClassifier`, `IsolationForest`) run on CPU via Joblib artifacts.
- **Honest separation of mock vs. real inference:** Scaffold mock responses are explicitly flagged (`is_mock=True`, `data_source="mock_scaffold_data"`). Real engine stubs raise `NotImplementedError` until implemented—never silently substituting fake predictions when real inference fails.

---

## 2. Module Dependency Graph

```text
                ┌──────────────────────────┐
                │          shared/         │
                │ schemas, enums, constants│
                └────────────┬─────────────┘
       ┌─────────────────────┼─────────────────────┐
       ▼                     ▼                     ▼
┌──────────────┐     ┌──────────────┐     ┌──────────────────┐
│ data_engine/ │     │  ai_engine/  │     │ decision_engine/ │
│  (Member 2)  │     │  (Member 1)  │     │    (Member 3)    │
└──────┬───────┘     └──────┬───────┘     └────────┬─────────┘
       │                    │                      │
       └────────────────────┼──────────────────────┘
                            ▼
                ┌──────────────────────────┐
                │         backend/         │
                │  FastAPI + SQLite + Orch │
                │        (Member 4)        │
                └────────────┬─────────────┘
                             │ REST / JSON
                             ▼
                ┌──────────────────────────┐
                │        frontend/         │
                │ React + TS + Vite + TW   │
                │        (Member 5)        │
                └──────────────────────────┘
```

---

## 3. Orchestration Pipeline (`backend/services/orchestrator.py`)

When `USE_MOCK_DATA=false`, `analyze_plant(snapshot)` coordinates the end-to-end intelligence pipeline:

1. **Snapshot Retrieval (`data_engine.simulator.get_plant_snapshot`)**: Fetches current telemetry across 3 production lines, 9 machines, 3 raw materials, 3 shifts, quality readings, and 5 customer orders.
2. **ML Inference & Anomaly Detection (`ai_engine.pipeline.run_ai_pipeline`)**:
   - `predict_disruptions(snapshot)` scores probability of `failure_within_60min` using the trained Random Forest model.
   - `detect_anomalies(snapshot)` computes Isolation Forest anomaly scores.
3. **Cascading Business Impact (`decision_engine.impact.calculate_business_impact`)**: Traverses the `NetworkX` production dependency graph (`build_dependency_graph`) to determine affected production lines, downstream customer orders, downtime hours, lost units, and INR financial exposure.
4. **What-If Intervention Comparison (`decision_engine.what_if.simulate_interventions`)**: Evaluates candidate mitigations, checks resource feasibility, and computes net INR savings.
5. **Prioritization (`decision_engine.risk.prioritize_alerts`)**: Ranks alerts by expected financial loss, urgency, and order deadline proximity.
6. **Generative AI Explanation (`ai_engine.llm.generate_recommendation`)**: Uses the NVIDIA OpenAI-compatible SDK to produce structured root-cause reasoning and action recommendations for selected high-priority alerts.

---

## 4. Safety & Simulation Boundaries

- **No real industrial actuation:** `POST /api/alerts/{alert_id}/approve` only updates simulated application state and logs an audit entry in SQLite (`simulated_only=True`).
- **Graceful startup without LLM credentials:** If `NVIDIA_API_KEY` is unset, FastAPI starts normally and `/api/health` reports `nvidia_configured: false`.
