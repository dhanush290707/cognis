# PlantPulse AI

**PlantPulse AI** is an AI-enabled manufacturing production disruption early warning and decision support platform built for a 3-hour, 5-developer TCS hackathon.

It combines synthetic manufacturing telemetry, predictive machine learning, anomaly detection, production dependency graph analysis, INR-denominated business impact estimation, what-if intervention simulation, and generative AI operational recommendations.

---

## Architecture Overview

PlantPulse AI uses a modular, single-process Python backend (`FastAPI`) and a `React + TypeScript + Vite` frontend, sharing strict data contracts via `shared/`.

```text
React Frontend (Vite :5173)
        │  REST / JSON (VITE_USE_MOCK_DATA toggle)
        ▼
FastAPI Backend (Uvicorn :8000) ──► SQLite (plantpulse.db)
        │
        ├──► Data Engine (telemetry simulator, scenario injection, dataset generator)
        ├──► AI Engine (Random Forest, Isolation Forest, NVIDIA LLM via OpenAI SDK)
        └──► Decision Engine (NetworkX dependency graph, INR impact, risk ranking, what-if)
```

For full details, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React
- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **Database:** SQLite
- **Machine Learning:** Scikit-learn (Random Forest, Isolation Forest), NumPy, Pandas, Joblib
- **Dependency Analysis:** NetworkX
- **Generative AI:** NVIDIA API via the OpenAI-compatible Python SDK (`openai`)
- **Configuration & Testing:** `python-dotenv`, `pydantic-settings`, `pytest`, `httpx`
- **Version Control:** Git and GitHub

---

## Installation & Environment Setup

### 1. Prerequisites

- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ and npm 10+
- Git

### 2. Python Virtual Environment & Backend Dependencies

#### macOS / Linux
```bash
cd PlantPulse-AI
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

#### Windows (PowerShell)
```powershell
cd PlantPulse-AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

#### Windows (Command Prompt)
```cmd
cd PlantPulse-AI
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

### 3. Frontend Dependencies

```bash
cd frontend
npm install
cp .env.example .env   # On Windows PowerShell: Copy-Item .env.example .env
```

---

## Running the Project

### Start the Backend (from `PlantPulse-AI/` with `.venv` active)

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Verify health:
```bash
curl http://localhost:8000/api/health
```

Interactive Swagger docs: `http://localhost:8000/docs`

### Start the Frontend (from `PlantPulse-AI/frontend/`)

```bash
npm run dev
```

Frontend URL: `http://localhost:5173`

### Run Smoke Tests (from `PlantPulse-AI/` with `.venv` active)

```bash
pytest
```

---

## Mock Mode vs. Real Integration Mode

Both frontend and backend support independent development via explicit mock toggles:

| Layer | Variable | `true` (Default Scaffold) | `false` (Integrated Mode) |
| :--- | :--- | :--- | :--- |
| **Backend** (`.env`) | `USE_MOCK_DATA` | Endpoints return clearly labelled `mock_scaffold_data` conforming to `shared/schemas.py`. | Endpoints invoke `data_engine`, `ai_engine`, and `decision_engine` via `orchestrator.analyze_plant()`. Unimplemented modules return HTTP `501` (`module_not_implemented`) rather than faking ML predictions. |
| **Frontend** (`frontend/.env`) | `VITE_USE_MOCK_DATA` | `src/services/api.ts` returns typed local mock data from `src/mocks/mockData.ts`. | `src/services/api.ts` sends live `fetch()` requests to `VITE_API_BASE_URL`. |

> **NVIDIA API Key:** Leave `NVIDIA_API_KEY` blank in `.env` during initial setup. The backend starts cleanly without it and reports `"nvidia_configured": false` on `/api/health`.

---

## Team Responsibilities & Git Branching Workflow

| Member | Module | Branch |
| :--- | :--- | :--- |
| Member 1 | AI/ML Engine (`ai_engine/`) | `feature/ai-engine` |
| Member 2 | Data Engine (`data_engine/`) | `feature/data-engine` |
| Member 3 | Decision Engine (`decision_engine/`) | `feature/decision-engine` |
| Member 4 | Backend API & Orchestration (`backend/`) | `feature/backend` |
| Member 5 | Frontend UI (`frontend/`) | `feature/frontend` |

### Branching Rules

1. Never commit directly to `main` during active hackathon sprints.
2. Create your assigned feature branch from `main`:
   ```bash
   git checkout -b feature/<your-module>
   ```
3. Only modify files inside your assigned module and `tests/` unless schema changes are agreed upon by the team.
4. Keep `.env`, `.venv/`, `node_modules/`, `*.db`, generated datasets, and trained `.joblib` artifacts untracked (enforced by `.gitignore`).
5. Merge feature branches into `main` via Pull Requests after verifying `pytest` and `npm run build`.

See [docs/TEAM_RESPONSIBILITIES.md](docs/TEAM_RESPONSIBILITIES.md) for detailed deliverables.

---

## Current Implementation Status

- [x] Directory structure, `.gitignore`, `.env.example`, `frontend/.env.example`, `requirements.txt`
- [x] Shared Pydantic schemas, enums, and constants (`shared/`)
- [x] Typed integration contract stubs with TODOs (`data_engine/`, `ai_engine/`, `decision_engine/`, `backend/services/orchestrator.py`)
- [x] Runnable FastAPI backend with SQLite initialization, CORS, standardized error handling, live `/api/health`, and labelled mock endpoints
- [x] Runnable React + TypeScript + Vite + Tailwind CSS + Recharts + Lucide frontend scaffold with layout shell, mock toggle, and typed API client
- [x] Smoke tests (`tests/test_schemas_and_health.py`) and architecture/API/data documentation (`docs/`)
- [ ] Member 1–5 module implementations (in progress on feature branches)
