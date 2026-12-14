# PlantPulse AI — Team Responsibilities & Integration Contracts

Hackathon constraints: **5 developers · 3 hours · independent feature branches**.

---

## Branching Map

- `main` — Protected integration baseline (always runnable).
- `feature/ai-engine` — Member 1
- `feature/data-engine` — Member 2
- `feature/decision-engine` — Member 3
- `feature/backend` — Member 4
- `feature/frontend` — Member 5

---

## Member Ownership & Deliverables

### Member 1 — AI/ML Engine (`feature/ai-engine`)
- **Owned Files:** `ai_engine/` (`train.py`, `predict.py`, `anomaly.py`, `llm.py`, `pipeline.py`)
- **Core Deliverables:**
  - `train_models(dataset_path)`: Chronological split training for `RandomForestClassifier` (`failure_within_60min`) and `IsolationForest`, persisted via `joblib` to `ai_engine/models/`.
  - `predict_disruptions(snapshot)`: CPU inference returning `PredictionResult` items with real probabilities (`[0, 1]`).
  - `detect_anomalies(snapshot)`: CPU anomaly scoring via Isolation Forest.
  - `generate_recommendation(prediction, impact, interventions)`: Structured `AIRecommendation` via NVIDIA OpenAI-compatible SDK (`openai`).
  - `run_ai_pipeline(snapshot)`: Unified prediction + anomaly merge.

### Member 2 — Data Engine (`feature/data-engine`)
- **Owned Files:** `data_engine/` (`generate_data.py`, `simulator.py`, `repository.py`)
- **Core Deliverables:**
  - `generate_training_data(num_records, seed)`: Generates chronological synthetic telemetry CSV with future-event `failure_within_60min` target into `data_engine/datasets/`.
  - `get_plant_snapshot()`: Returns live simulated `PlantSnapshot` across 3 lines, 9 machines, 3 materials, 3 shifts, quality, and 5 orders.
  - `inject_scenario(scenario_type, entity_id)`: Injects machine degradation, material shortage, workforce shortage, or quality deviation into simulated state.

### Member 3 — Decision Engine (`feature/decision-engine`)
- **Owned Files:** `decision_engine/` (`dependency_graph.py`, `impact.py`, `risk.py`, `what_if.py`, `pipeline.py`)
- **Core Deliverables:**
  - `build_dependency_graph(snapshot)`: Builds `networkx.DiGraph` mapping machines/materials/shifts → production lines → customer orders.
  - `calculate_business_impact(prediction, snapshot)`: Quantifies downstream downtime, lost units, and INR financial loss (handling `probability=None`).
  - `simulate_interventions(prediction, impact, snapshot)`: Evaluates feasibility, total cost, residual loss, and net savings in INR.
  - `prioritize_alerts(alerts)`: Ranks `DisruptionAlert` items by expected financial exposure, urgency, and deadlines.

### Member 4 — Backend (`feature/backend`)
- **Owned Files:** `backend/` (`main.py`, `config.py`, `database.py`, `routes/*`, `services/orchestrator.py`)
- **Core Deliverables:**
  - FastAPI app lifecycle, SQLite schema/queries, CORS, and standardized `ErrorResponse` handling.
  - `analyze_plant(snapshot)`: 6-step orchestration integrating Data, AI, and Decision engines.
  - Transition routes from `USE_MOCK_DATA=true` mock providers to live engine orchestration while preserving honest error reporting when inference fails.

### Member 5 — Frontend (`feature/frontend`)
- **Owned Files:** `frontend/src/` (`components/`, `pages/`, `services/`, `types/`, `hooks/`, `mocks/`, `App.tsx`)
- **Core Deliverables:**
  - Unified manufacturing control-tower dashboard in React, TypeScript, Tailwind CSS, Recharts, and Lucide React.
  - KPI cards, production line charts, 9-machine health matrix, prioritized alert feed, cascading impact view, what-if comparison UI, AI recommendation drawer, and simulated intervention approval button.
  - Seamless switching between `VITE_USE_MOCK_DATA=true` and `VITE_USE_MOCK_DATA=false`.
