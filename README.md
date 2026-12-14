# PlantPulse AI

**Predict. Prevent. Preserve.**

AI-Powered Manufacturing Disruption Prediction and Prevention System

## Overview

PlantPulse AI is a comprehensive manufacturing intelligence platform that uses predictive machine learning and generative AI to detect, analyze, and prevent production disruptions before they occur.

## Architecture

The project is divided into five independent modules that can be developed in parallel:

| Module | Description | Tech Stack |
|--------|-------------|------------|
| `ai_engine/` | Predictive ML and Generative AI | Python, Scikit-learn, Joblib, NVIDIA Nemotron/Gemini |
| `data_engine/` | Data generation and simulation | Python, Pandas, NumPy, SQLite |
| `decision_engine/` | Business impact and dependency analysis | Python, NetworkX, NumPy |
| `backend/` | FastAPI backend and integration | FastAPI, Pydantic, SQLite |
| `frontend/` | React dashboard and UI | React, TypeScript, Tailwind CSS, Recharts |

## Getting Started

### Prerequisites

- Node.js 18+ and npm (for frontend)
- Python 3.10+ (for backend)
- Git

### Frontend Setup

1. Navigate to the frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Create environment file:
```bash
cp .env.example .env
```

4. Configure `.env`:
```
VITE_API_URL=http://localhost:8000
VITE_DEMO_MODE=true
```

5. Run the development server:
```bash
npm run dev
```

The frontend will be available at `http://localhost:3000`

### Backend Setup (Coming Soon)

The backend module is being developed by the Backend & Integration Engineer.

## Features

### Frontend Features

- **Overview Dashboard**: Real-time KPIs, production efficiency trends, machine health
- **Disruption Monitoring**: AI-powered failure predictions with risk levels
- **AI Insights (PlantPulse Copilot)**: Conversational AI for contextual insights
- **Business Impact Analysis**: Financial and operational impact calculations
- **What-If Simulator**: Compare intervention strategies and outcomes
- **Dependency Graph**: Visualize production dependencies
- **Alert Management**: Monitor, acknowledge, and resolve alerts

### Demo Mode

The frontend includes a demo mode that works without a backend. Set `VITE_DEMO_MODE=true` in `.env` to enable it. This is useful for:
- Frontend development and testing
- Demonstrations without backend setup
- UI/UX prototyping

## API Contracts

The frontend uses the following API endpoints:

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/dashboard` | Plant overview and KPIs |
| GET | `/api/machines` | Machine health and status |
| GET | `/api/alerts` | Prioritized disruption alerts |
| GET | `/api/alerts/{id}/impact` | Cascading business impact |
| POST | `/api/simulate` | Compare preventive interventions |
| POST | `/api/scenario` | Inject a simulated disruption |
| POST | `/api/recommend` | Generate AI explanations |
| POST | `/api/alerts/{id}/approve` | Approve an intervention |

## Team Structure

| Member | Role | Git Branch |
|--------|------|------------|
| Member 1 | AI/ML Engineer | `feature/ai-engine` |
| Member 2 | Data Engineering | `feature/data-engine` |
| Member 3 | Decision Engine | `feature/decision-engine` |
| Member 4 | Backend Engineer | `feature/backend` |
| Member 5 | Frontend Engineer | `feature/frontend` |

## Development Workflow

1. Each member works on their respective branch
2. Follow the common API contracts for integration
3. Use mock data during development (demo mode)
4. Integrate modules after core functionality is complete
5. Test end-to-end workflows before demo

## Key Workflow: Disruption Prediction → Impact → Simulation → AI

The most important demonstration flow:

1. **Disruption Prediction**: View predicted disruptions on the Disruptions page
2. **Business Impact**: Select an alert to view its cascading business impact
3. **What-If Simulation**: Use the simulator to compare intervention strategies
4. **AI Recommendation**: Ask PlantPulse Copilot for recommendations

## Technology Stack

| Layer | Technology |
|-------|------------|
| Frontend | React + TypeScript + Tailwind CSS |
| Backend | Python FastAPI |
| Database | SQLite |
| Data Generation | NumPy + Pandas |
| Predictive AI | Random Forest |
| Anomaly Detection | Isolation Forest |
| Generative AI | NVIDIA Nemotron / Gemini |
| Dependency Analysis | NetworkX |
| Visualization | Recharts |
| Version Control | GitHub |

## License

Proprietary - Hackathon Project

## Contact

For questions about the frontend, contact the Frontend Engineer.
