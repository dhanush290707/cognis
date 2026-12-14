# Cognis — Team Responsibilities & Integration Contracts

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
- **Owned Files:** `ai_engine/` (`features.py`, `train.py`, `model_loader.py`, `risk_config.py`, `predict.py`, `anomaly.py`, `operational_risks.py`, `pipeline.py`, `llm.py`, `smoke_demo.py`)
- **Core Deliverables:**
  - `engineer_features(df)` / `FEATURE_COLUMNS`: Causal per-machine trailing feature pipeline shared by training and inference.
  - `train_models(dataset_path)`: Chronological 70/15/15 split with 60-minute purge gaps for `RandomForestClassifier` (`failure_within_60min`) and `IsolationForest`, persisted via `joblib` to `ai_engine/models/`.
  - `predict_disruptions(snapshot, historical_readings=...)` & `detect_anomalies(...)`: CPU inference returning `PredictionResult` items with synthetic probability estimates and raw anomaly scores.
  - `detect_operational_risks(...)`: Deterministic material, workforce, and quality risk detections.
  - `generate_recommendation(prediction, impact, interventions)`: Grounded `AIRecommendation` via NVIDIA Nemotron (`openai` SDK) with deterministic fallback and fingerprint caching.

### Member 2 — Data Engine (`feature/data-engine`)
- **Owned Files:** `data_engine/` (`config.py`, `preprocess.py`, `generate_data.py`, `data_loader.py`, `validate_data.py`, `simulator.py`, `repository.py`)
- **Core Deliverables:**
  - `generate_data.py` & `preprocess.py`: Generates synthetic operational CSV datasets (calibrated against AI4I envelopes) with future-event `failure_within_60min` target.
  - `data_loader.py`: JSON-serializable accessors for machine, inventory, workforce, production, quality, maintenance, and customer order datasets.
  - `get_plant_snapshot()`: Returns live simulated `PlantSnapshot` across 3 lines, 9 machines, 3 materials, 3 shifts, quality, and 5 orders.
  - `inject_scenario(scenario_type, entity_id)`: Injects machine degradation, material shortage, workforce shortage, or quality deviation into simulated state.
  - `repository.py`: Persistence and historical retrieval (`OperationalRepository`).

### Member 3 — Decision Engine (`feature/decision-engine`)
- **Owned Files:** `decision_engine/` (`dependency_graph.py`, `impact.py`, `risk.py`, `what_if.py`, `pipeline.py`)
- **Core Deliverables:**
  - `build_dependency_graph(snapshot)`: Builds `networkx.DiGraph` mapping machines/materials/shifts → production lines → customer orders.
  - `calculate_business_impact(prediction, snapshot)`: Quantifies downstream downtime, lost units, and INR financial loss (handling `probability=None`).
  - `simulate_interventions(prediction, impact, snapshot)`: Evaluates feasibility, total cost, residual loss, and net savings in INR.
  - `prioritize_alerts(alerts)`: Ranks `DisruptionAlert` items by expected financial exposure, urgency, and deadlines.

### Member 4 — Backend (`feature/backend`)
- **Owned Files:** `backend/` (`main.py`, `config.py`, `database.py`, `schemas.py`, `models/*`, `routes/*`, `services/*`)
- **Core Deliverables:**
  - FastAPI app lifecycle, SQLAlchemy/SQLite persistence (`database.py`, `models/database_models.py`), CORS, and standardized `ErrorResponse` handling.
  - Modular adapter services (`services/data_service.py`, `services/ai_service.py`, `services/decision_service.py`, `services/integration_service.py`) and REST endpoints (`/api/health`, `/api/dashboard`, `/api/machines`, `/api/alerts`, `/api/alerts/{alert_id}/impact`, `/api/scenario`, `/api/simulate`, `/api/recommend`, `/api/alerts/{alert_id}/approve`, `/api/alerts/approvals`, `/api/workflow/run`).
  - Honest separation of `USE_MOCK_DATA=true` adapter responses from live engine orchestration (returning HTTP `501` when live dependencies are unimplemented).

### Member 5 — Frontend (`feature/frontend`)
- **Owned Files:** `frontend/src/` (`components/`, `pages/`, `services/`, `types/`, `hooks/`, `mocks/`, `App.tsx`)
- **Core Deliverables:**
  - Unified manufacturing control-tower dashboard in React, TypeScript, Tailwind CSS, Recharts, and Lucide React.
  - KPI cards, production line charts, 9-machine health matrix, prioritized alert feed, cascading impact view, what-if comparison UI, AI recommendation drawer, and simulated intervention approval button.
  - Seamless switching between `VITE_USE_MOCK_DATA=true` and `VITE_USE_MOCK_DATA=false`.
