# PlantPulse AI — API Contracts

Base URL (local development): `http://localhost:8000/api`

All timestamps follow **ISO 8601** (UTC), all financial values are in **INR**, and probabilities are in `[0.0, 1.0]` (`null` when unavailable).

---

## Standard Error Format

All error responses (`404`, `422`, `500`, `501`) return `ErrorResponse`:

```json
{
  "error": "module_not_implemented",
  "message": "TODO (Member 4): Implement analyze_plant(snapshot) orchestration in backend/services/orchestrator.py.",
  "details": {
    "use_mock_data": false
  },
  "timestamp": "2026-12-14T07:30:00Z",
  "path": "/api/dashboard"
}
```

---

## 1. `GET /api/health`

Immediate liveness, configuration, and SQLite readiness check.

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "PlantPulse AI",
  "version": "0.1.0",
  "environment": "development",
  "use_mock_data": true,
  "nvidia_configured": false,
  "database_ready": true,
  "timestamp": "2026-12-14T07:30:00Z"
}
```

---

## 2. `GET /api/dashboard`

Returns top-level plant KPIs, current `PlantSnapshot`, and prioritized `DisruptionAlert` items.

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "kpis": {
    "overall_oee_percent": 88.3,
    "active_alerts_count": 2,
    "critical_machines_count": 1,
    "total_expected_loss_inr": 566700.0,
    "currency": "INR"
  },
  "snapshot": { "...": "PlantSnapshot object" },
  "top_alerts": [ "...": "List of DisruptionAlert objects" ]
}
```

---

## 3. `GET /api/machines`

Returns telemetry readings for all 9 monitored machines.

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "machines": [
    {
      "machine_id": "M-A2",
      "production_line_id": "LINE-A",
      "timestamp": "2026-12-14T07:30:00Z",
      "temperature_c": 92.8,
      "vibration_mm_s": 6.9,
      "operating_hours": 2890.0,
      "hours_since_maintenance": 465.0,
      "cycle_time_seconds": 24.6,
      "machine_status": "critical"
    }
  ],
  "total_count": 9
}
```

---

## 4. `GET /api/alerts`

Returns all prioritized disruption alerts.

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "alerts": [
    {
      "alert_id": "ALT-MOCK-001",
      "prediction": {
        "entity_id": "M-A2",
        "disruption_type": "machine_failure",
        "probability": 0.84,
        "anomaly_score": 0.79,
        "prediction_window_minutes": 60,
        "risk_level": "critical",
        "contributing_factors": [
          "MOCK_SCAFFOLD: Spindle temperature 92.8°C exceeds nominal range"
        ],
        "timestamp": "2026-12-14T07:30:00Z"
      },
      "business_impact": {
        "affected_production_lines": ["LINE-A", "LINE-C"],
        "affected_customer_orders": ["ORD-101", "ORD-105"],
        "estimated_downtime_hours": 3.5,
        "estimated_units_lost": 420.0,
        "estimated_financial_loss": 447500.0,
        "expected_financial_loss": 375900.0
      },
      "interventions": [],
      "recommendation": null,
      "status": "open",
      "created_at": "2026-12-14T07:30:00Z"
    }
  ],
  "total_count": 2
}
```

---

## 5. `GET /api/alerts/{alert_id}/impact`

Returns cascading business impact and dependency path for a given alert.

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "alert_id": "ALT-MOCK-001",
  "business_impact": {
    "affected_production_lines": ["LINE-A", "LINE-C"],
    "affected_customer_orders": ["ORD-101", "ORD-105"],
    "estimated_downtime_hours": 3.5,
    "estimated_units_lost": 420.0,
    "estimated_financial_loss": 447500.0,
    "expected_financial_loss": 375900.0
  },
  "dependency_path": ["M-A2", "LINE-A", "LINE-C", "ORD-101", "ORD-105"]
}
```

---

## 6. `POST /api/scenario`

Injects a simulated disruption scenario into the plant state.

**Request:**
```json
{
  "scenario_type": "machine_degradation",
  "entity_id": "M-A2",
  "severity": 0.85
}
```

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "scenario_type": "machine_degradation",
  "entity_id": "M-A2",
  "message": "Mock scenario 'machine_degradation' injected for 'M-A2'.",
  "snapshot": { "...": "Updated PlantSnapshot" },
  "generated_alerts": [ "...": "Updated DisruptionAlert list" ]
}
```

---

## 7. `POST /api/simulate`

Compares feasible what-if interventions for an alert.

**Request:**
```json
{
  "alert_id": "ALT-MOCK-001",
  "intervention_ids": ["INT-MOCK-001", "INT-MOCK-002"]
}
```

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "alert_id": "ALT-MOCK-001",
  "baseline_expected_loss_inr": 375900.0,
  "interventions": [
    {
      "intervention_id": "INT-MOCK-001",
      "title": "Immediate Preventive Bearing Swap & Reroute",
      "description": "Pause M-A2 for 45-minute bearing replacement and temporarily route priority batch to M-A3.",
      "intervention_cost": 48000.0,
      "estimated_residual_loss": 72000.0,
      "estimated_total_cost": 120000.0,
      "estimated_savings": 255900.0,
      "estimated_delay_minutes": 45,
      "feasible": true,
      "feasibility_reason": "Maintenance crew and spare bearing kit available on SHIFT-MORNING."
    }
  ],
  "best_intervention_id": "INT-MOCK-001"
}
```

---

## 8. `POST /api/recommend`

Generates or retrieves structured AI root-cause reasoning and intervention guidance.

**Request:**
```json
{
  "alert_id": "ALT-MOCK-001"
}
```

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "alert_id": "ALT-MOCK-001",
  "recommendation": {
    "summary": "[MOCK SCAFFOLD] High probability of M-A2 spindle failure within 60 minutes threatening ORD-101 and downstream Line C assembly.",
    "likely_root_causes": [
      "Bearing wear after 465 operating hours without lubrication cycle",
      "Elevated thermal load under peak stamping cadence"
    ],
    "recommended_intervention_id": "INT-MOCK-001",
    "reasoning": "Immediate 45-minute maintenance swap avoids a 3.5-hour unscheduled stoppage and saves an estimated ₹2,55,900.",
    "urgency": "critical",
    "suggested_department": "Predictive Maintenance & Line A Operations"
  }
}
```

---

## 9. `POST /api/alerts/{alert_id}/approve`

Approves an intervention in **simulated application state only** (records approval in SQLite; never triggers real equipment).

**Request:**
```json
{
  "intervention_id": "INT-MOCK-001",
  "approved_by": "Plant Supervisor",
  "notes": "Proceed during upcoming line changeover."
}
```

**Response (`200 OK`):**
```json
{
  "is_mock": true,
  "data_source": "mock_scaffold_data",
  "alert_id": "ALT-MOCK-001",
  "intervention_id": "INT-MOCK-001",
  "new_status": "approved",
  "simulated_only": true,
  "message": "Simulated intervention 'INT-MOCK-001' approved for alert 'ALT-MOCK-001'. No real industrial equipment was modified.",
  "approved_at": "2026-12-14T07:35:00Z"
}
```
