# Cognis — Data Engine & Simulation Module

Owned by: Member 2 — Data Engineering and Simulation.

Generates, validates, and serves synthetic manufacturing operational data for
the Cognis disruption-prediction platform, and simulates five disruption
scenarios on top of a live `PlantSnapshot`.

## Layout

```
data_engine/
├── datasets/
│   ├── raw/ai4i+2020+predictive+maintenance+dataset/ai4i2020.csv   (source, never modified)
│   └── processed/                                                  (generated outputs)
│       ├── machine_history.csv      8,100 rows — 9 machines, 5-min telemetry
│       ├── inventory_data.csv       hourly stock snapshots, 3 materials
│       ├── workforce_data.csv       daily attendance, 36 employees, 3 shifts
│       ├── production_data.csv      hourly line output, linked to machine state
│       ├── quality_data.csv         inspections, defect_rate = defective/inspected
│       ├── maintenance_data.csv     preventive + corrective + overdue events
│       ├── customer_orders.csv      24 orders across lines/priorities
│       └── simulation_events.csv    timestamped scenario injection log
├── generate_data.py    # python -m data_engine.generate_data
├── preprocess.py       # python -m data_engine.preprocess
├── validate_data.py    # python -m data_engine.validate_data
├── data_loader.py      # backend-facing JSON-safe accessors
├── simulator.py        # PlantSnapshot builder + 5 disruption scenarios
├── config.py           # paths, seed, domain mappings
├── requirements.txt
└── README.md
```

## Execution

```bash
pip install -r data_engine/requirements.txt   # from repo root / cognis/

python -m data_engine.generate_data    # generate all 7 CSVs + summary
python -m data_engine.preprocess       # inspect/clean AI4I + regenerate history
python -m data_engine.validate_data    # validation report for all datasets
```

## Simulator usage

```python
from data_engine.simulator import get_plant_snapshot, inject_scenario, run_scenario
from shared.enums import ScenarioType

snapshot = get_plant_snapshot()                      # normal operation
snapshot = inject_scenario(ScenarioType.MATERIAL_SHORTAGE, "MAT-STEEL")

# Or the extended 5-scenario API (adds cascading_disruption):
run_scenario("cascading_disruption", "M-A1", severity=0.9)
snapshot = get_plant_snapshot()                      # reflects active scenarios
```

## Compatibility notes

- Machine/line/material/shift IDs follow `shared.constants`
  (`M-A1…M-C3`, `LINE-A/B/C`, `MAT-*`, `SHIFT-*`), **not** the `M01`/`Line_A`
  naming in the original brief — the shared contract is authoritative.
- `get_plant_snapshot()` / `inject_scenario()` keep their existing signatures
  and now return real `PlantSnapshot` objects instead of raising
  `NotImplementedError`.
- `data_loader.get_latest_plant_data()` returns a JSON-serializable dict of
  the latest state of all seven categories for backend integration.
- `failure_within_60min` is derived strictly from simulated failures in
  `(t, t+60min]`; it is a label column, never a model input feature.
