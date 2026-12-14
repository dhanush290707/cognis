# PlantPulse AI - Setup Guide

## Quick Start for Frontend

### Prerequisites Check

Ensure you have Node.js 18+ installed:
```bash
node --version
npm --version
```

If Node.js is not installed, download it from https://nodejs.org/

### Frontend Installation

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

4. Edit `.env` if needed (defaults work for demo mode):
```
VITE_API_URL=http://localhost:8000
VITE_DEMO_MODE=true
```

5. Start the development server:
```bash
npm run dev
```

6. Open your browser to `http://localhost:3000`

### What's Included

The frontend is complete and includes:

- ✅ Complete React + TypeScript + Vite setup
- ✅ Tailwind CSS with custom dark theme
- ✅ All 7 pages implemented:
  - Overview Dashboard
  - Disruption Monitoring
  - AI Insights (PlantPulse Copilot)
  - Business Impact Analysis
  - What-If Simulator
  - Dependency Graph
  - Alert Management
- ✅ Responsive sidebar navigation
- ✅ API service layer with TypeScript interfaces
- ✅ Mock data service for demo mode
- ✅ Reusable UI components
- ✅ Data visualization with Recharts
- ✅ Icons with Lucide React

### Demo Mode

The frontend works in demo mode without a backend. The demo mode:
- Uses mock data for all API calls
- Displays a "DEMO MODE" indicator in the sidebar
- Allows full UI exploration and testing

To disable demo mode and connect to a real backend:
1. Set `VITE_DEMO_MODE=false` in `.env`
2. Ensure the backend is running at `VITE_API_URL`
3. The app will attempt real API calls

### Building for Production

```bash
npm run build
```

The built files will be in the `dist/` directory.

### Preview Production Build

```bash
npm run preview
```

## Troubleshooting

### "npm command not found"
- Install Node.js from https://nodejs.org/
- Restart your terminal after installation

### Port 3000 already in use
- Change the port in `vite.config.ts`:
```ts
server: {
  port: 3001, // Change to available port
  host: true,
}
```

### TypeScript errors
- Ensure all dependencies are installed: `npm install`
- Try deleting `node_modules` and reinstalling

## Project Structure

```
PlantPulse-AI/
├── frontend/              # React application (COMPLETE)
│   ├── src/
│   │   ├── components/    # Reusable components
│   │   ├── pages/         # Page components
│   │   ├── services/      # API and mock data
│   │   └── lib/           # Utilities
│   ├── package.json
│   └── vite.config.ts
├── ai_engine/             # AI/ML module (TO BE CREATED)
├── data_engine/           # Data simulation (TO BE CREATED)
├── decision_engine/       # Business logic (TO BE CREATED)
├── backend/               # FastAPI backend (TO BE CREATED)
├── README.md
├── .env.example
└── .gitignore
```

## Next Steps for Team

1. **Frontend Engineer**: Frontend is complete. Start testing and refining.
2. **AI/ML Engineer**: Create `ai_engine/` module with train.py, predict.py, anomaly.py, llm.py
3. **Data Engineer**: Create `data_engine/` module with synthetic data generation
4. **Decision Engineer**: Create `decision_engine/` module with dependency graph and impact analysis
5. **Backend Engineer**: Create `backend/` module with FastAPI endpoints

All modules should follow the API contracts defined in the main README.
