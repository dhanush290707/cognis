# PlantPulse AI - Frontend

AI-Powered Manufacturing Disruption Prediction and Prevention System

## Overview

PlantPulse AI is a comprehensive manufacturing dashboard that provides real-time monitoring, predictive analytics, and decision support for production disruption management.

## Features

- **Overview Dashboard**: Real-time KPIs, production efficiency trends, machine health monitoring
- **Disruption Monitoring**: AI-powered failure predictions with risk assessment
- **AI Insights (PlantPulse Copilot)**: Conversational AI interface for contextual insights
- **Business Impact Analysis**: Financial and operational impact calculations
- **What-If Simulator**: Compare intervention strategies and outcomes
- **Dependency Graph**: Visualize production dependencies and cascading effects
- **Alert Management**: Monitor, acknowledge, and resolve disruption alerts

## Tech Stack

- React 18
- TypeScript
- Vite
- Tailwind CSS
- Recharts (Data Visualization)
- Lucide React (Icons)
- React Router DOM
- Axios

## Installation

1. Install dependencies:
```bash
npm install
```

2. Create environment file:
```bash
cp .env.example .env
```

3. Configure environment variables in `.env`:
```
VITE_API_URL=http://localhost:8000
VITE_DEMO_MODE=true
```

## Running the Application

### Development Mode
```bash
npm run dev
```

The application will be available at `http://localhost:3000`

### Production Build
```bash
npm run build
```

### Preview Production Build
```bash
npm run preview
```

## Project Structure

```
frontend/
├── src/
│   ├── components/
│   │   ├── Layout.tsx          # Main layout with sidebar navigation
│   │   └── ui/
│   │       ├── Button.tsx      # Reusable button component
│   │       ├── Card.tsx        # Card components
│   │       ├── StatCard.tsx    # KPI stat card
│   │       ├── Loading.tsx     # Loading spinner
│   │       └── EmptyState.tsx   # Empty state component
│   ├── pages/
│   │   ├── Overview.tsx        # Main dashboard
│   │   ├── Disruptions.tsx     # Disruption monitoring
│   │   ├── AIInsights.tsx      # AI Copilot interface
│   │   ├── BusinessImpact.tsx  # Business impact analysis
│   │   ├── WhatIfSimulator.tsx # What-if simulation
│   │   ├── DependencyGraph.tsx # Dependency visualization
│   │   └── AlertManagement.tsx # Alert management
│   ├── services/
│   │   ├── api.ts              # API service layer
│   │   ├── api.types.ts        # TypeScript interfaces
│   │   └── mock-data.ts        # Mock data for demo mode
│   ├── lib/
│   │   └── utils.ts            # Utility functions
│   ├── App.tsx                 # Main app with routing
│   ├── main.tsx                # Entry point
│   └── index.css               # Global styles with Tailwind
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
├── tailwind.config.js
└── postcss.config.js
```

## API Integration

The frontend connects to the FastAPI backend using the following endpoints:

- `GET /api/dashboard` - Dashboard overview data
- `GET /api/machines` - Machine health and status
- `GET /api/alerts` - Disruption alerts
- `GET /api/alerts/{id}/impact` - Business impact analysis
- `POST /api/simulate` - What-if simulation
- `POST /api/scenario` - Inject disruption scenario
- `POST /api/recommend` - AI recommendations
- `POST /api/alerts/{id}/approve` - Approve intervention

## Demo Mode

When `VITE_DEMO_MODE=true`, the application uses mock data and works without a backend. This is useful for:
- Frontend development and testing
- Demonstrations without backend setup
- UI/UX prototyping

A visible "DEMO MODE" indicator appears in the sidebar when demo mode is active.

## Key Workflows

### Disruption Prediction → Business Impact → What-If Simulation → AI Recommendation

1. **Monitor Disruptions**: View predicted disruptions on the Disruptions page
2. **Analyze Impact**: Select an alert to view its business impact
3. **Simulate Interventions**: Use the What-If Simulator to compare intervention strategies
4. **Get AI Insights**: Ask PlantPulse Copilot for recommendations and explanations

## Design System

- **Colors**: Dark navy/charcoal theme with electric blue and cyan accents
- **Typography**: Clean, professional sans-serif fonts
- **Components**: Modular, reusable UI components
- **Responsive**: Optimized for desktop and tablet

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| VITE_API_URL | Backend API base URL | http://localhost:8000 |
| VITE_DEMO_MODE | Enable demo mode with mock data | true |

## Browser Support

- Chrome (recommended)
- Firefox
- Edge
- Safari

## License

Proprietary - Hackathon Project
