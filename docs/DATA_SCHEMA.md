# Cognis — Data Schema & ML Dataset Specification

Canonical Python models live in `shared/schemas.py` and `shared/enums.py`. Matching TypeScript interfaces live in `frontend/src/types/`.

**Conventions:**
- **Timestamps:** ISO 8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`)
- **Currency:** Indian Rupees (`INR`)
- **Probabilities:** Float in `[0.0, 1.0]` (`null` when unavailable)

---

## 1. Synthetic Manufacturing Environment Topology

| Resource Type | Count | Identifiers |
| :--- | :--- | :--- |
| **Production Lines** | 3 | `LINE-A` (Precision Stamping), `LINE-B` (Polymer Molding), `LINE-C` (Final Electronics Assembly) |
| **Machines** | 9 | `M-A1`, `M-A2`, `M-A3` (Line A); `M-B1`, `M-B2`, `M-B3` (Line B); `M-C1`, `M-C2`, `M-C3` (Line C) |
| **Raw Material Categories** | 3 | `MAT-STEEL`, `MAT-POLYMER`, `MAT-ELECTRONICS` |
| **Workforce Shifts** | 3 | `SHIFT-MORNING`, `SHIFT-AFTERNOON`, `SHIFT-NIGHT` |
| **Customer Orders** | 5 | `ORD-101`, `ORD-102`, `ORD-103`, `ORD-104`, `ORD-105` |

### Supported Disruption Scenarios (`ScenarioType`)
1. `machine_degradation` — Progressive thermal, vibration, and cycle-time drift leading to machine failure.
2. `material_shortage` — Inventory depletion below safety minimum while replenishment ETA exceeds runway.
3. `workforce_shortage` — Available shift workers drop below required line staffing.
4. `quality_deviation` — Elevated `rejected_units` and `defect_rate` above quality tolerance.

---

## 2. Shared Entities & Units

### `MachineReading`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `machine_id` | `str` | Identifier |
| `production_line_id` | `str` | Identifier |
| `timestamp` | `datetime` | ISO 8601 |
| `temperature_c` | `float` | Degrees Celsius (°C) |
| `vibration_mm_s` | `float` | mm/s RMS (`>= 0`) |
| `operating_hours` | `float` | Hours (`>= 0`) |
| `hours_since_maintenance` | `float` | Hours (`>= 0`) |
| `cycle_time_seconds` | `float` | Seconds (`> 0`) |
| `machine_status` | `MachineStatus` | `operational \| degraded \| critical \| down \| maintenance` |

### `InventoryStatus`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `material_id` | `str` | Identifier |
| `production_line_id` | `str` | Identifier |
| `available_quantity` | `float` | kg or units (`>= 0`) |
| `hourly_consumption` | `float` | kg/h or units/h (`>= 0`) |
| `replenishment_eta_hours` | `float` | Hours (`>= 0`) |
| `minimum_stock_level` | `float` | kg or units (`>= 0`) |

### `WorkforceStatus`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `shift_id` | `str` | Identifier |
| `production_line_id` | `str` | Identifier |
| `required_workers` | `int` | Headcount (`>= 0`) |
| `available_workers` | `int` | Headcount (`>= 0`) |

### `QualityReading`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `production_line_id` | `str` | Identifier |
| `timestamp` | `datetime` | ISO 8601 |
| `inspected_units` | `int` | Units (`>= 0`) |
| `rejected_units` | `int` | Units (`>= 0`) |
| `defect_rate` | `float` | Ratio in `[0.0, 1.0]` |

### `ProductionLine`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `production_line_id` | `str` | Identifier |
| `name` | `str` | Display name |
| `target_units_per_hour` | `float` | Units/hour (`>= 0`) |
| `actual_units_per_hour` | `float` | Units/hour (`>= 0`) |
| `cost_per_downtime_hour` | `float` | INR/hour (`>= 0`) |

### `CustomerOrder`
| Field | Type | Unit / Range |
| :--- | :--- | :--- |
| `order_id` | `str` | Identifier |
| `production_line_id` | `str` | Identifier |
| `quantity` | `int` | Units (`> 0`) |
| `remaining_quantity` | `int` | Units (`>= 0`) |
| `delivery_deadline` | `datetime` | ISO 8601 |
| `priority` | `OrderPriority` | `low \| medium \| high \| critical` |
| `delay_penalty` | `float` | INR (`>= 0`) |

### Composite & Intelligence Entities
- **`PlantSnapshot`**: `timestamp`, `machine_readings`, `inventory`, `workforce`, `quality`, `production_lines`, `customer_orders`
- **`PredictionResult`**: `entity_id`, `disruption_type` (`DisruptionType`), `probability` (`float | None` in `[0, 1]`), `anomaly_score` (`float | None`), `prediction_window_minutes` (`int`, minutes), `risk_level` (`RiskLevel`), `contributing_factors` (`list[str]`), `timestamp`
- **`BusinessImpact`**: `affected_production_lines`, `affected_customer_orders`, `estimated_downtime_hours` (h), `estimated_units_lost` (units), `estimated_financial_loss` (INR), `expected_financial_loss` (INR, nullable)
- **`Intervention`**: `intervention_id`, `title`, `description`, `intervention_cost` (INR), `estimated_residual_loss` (INR), `estimated_total_cost` (INR), `estimated_savings` (INR), `estimated_delay_minutes` (min), `feasible` (`bool`), `feasibility_reason` (`str`)
- **`AIRecommendation`**: `summary`, `likely_root_causes`, `recommended_intervention_id`, `reasoning`, `urgency` (`RiskLevel`), `suggested_department`
- **`DisruptionAlert`**: `alert_id`, `prediction`, `business_impact`, `interventions`, `recommendation` (`AIRecommendation | None`), `status` (`AlertStatus`), `created_at`

---

## 3. ML Training Dataset Contract (`data_engine/generate_data.py`)

### Primary Machine Telemetry Dataset (`data_engine/datasets/machine_history.csv`)
Generated by `generate_training_data()` at 5-minute chronological intervals across all 9 machines:
- Columns (`shared.constants.MACHINE_HISTORY_COLUMNS`):
  - `machine_id`, `production_line_id`, `timestamp` (ISO 8601 UTC)
  - `temperature_c` (°C), `vibration_mm_s` (mm/s), `operating_hours` (h), `hours_since_maintenance` (h), `cycle_time_seconds` (s)
  - `failure_within_60min` (`0` or `1`, derived strictly from simulated failure events in `(t, t + 60 min]`)

### Extended Plant-Wide Feature Columns (`shared.constants.ML_FEATURE_COLUMNS`)
- Metadata: `timestamp` (ISO 8601), `machine_id`, `production_line_id`
- Features (`shared.constants.ML_FEATURE_COLUMNS`):
  - `temperature_c` (°C)
  - `vibration_mm_s` (mm/s)
  - `operating_hours` (h)
  - `hours_since_maintenance` (h)
  - `cycle_time_seconds` (s)
  - `defect_rate` (`[0.0, 1.0]`)
  - `available_workers_ratio` (`available_workers / required_workers`)
  - `material_hours_remaining` (`available_quantity / hourly_consumption`)
- Target (`shared.constants.ML_TARGET_COLUMN`):
  - `failure_within_60min` (`0` or `1`)

### Labeling & Data Leakage Prevention Rules
1. **Future-Event Target:** `failure_within_60min = 1` **only** if a simulated failure/breakdown event actually occurs within `(t, t + 60 min]` in the synthetic time-series simulation—**never** computed deterministically from instantaneous feature thresholds (which would cause trivial rule memorization).
2. **Chronological Train/Test Split:** Sort records strictly by `timestamp` ascending and split chronologically (e.g., earliest 80% for training, latest 20% for evaluation). Random row shuffling across time is prohibited to prevent temporal data leakage.
3. **Isolation Forest Baseline:** Train the anomaly detector exclusively on healthy baseline periods within the training window.
