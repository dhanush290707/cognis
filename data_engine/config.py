"""Configuration and shared constants for the Cognis data engine.

All paths are resolved relative to this file so the module works regardless
of the current working directory.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
MODULE_DIR = Path(__file__).resolve().parent
DATASETS_DIR = MODULE_DIR / "datasets"
RAW_DIR = DATASETS_DIR / "raw"
PROCESSED_DIR = DATASETS_DIR / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

# Optional reference dataset path (UCI AI4I 2020 is only needed by
# ``data_engine.preprocess`` and is resolved lazily at runtime).
def get_ai4i_csv(raw_dir: Path | None = None) -> Path:
    """Resolve the optional raw AI4I 2020 CSV lazily for preprocessing."""
    search_root = raw_dir if raw_dir is not None else RAW_DIR
    match = next(search_root.rglob("ai4i2020.csv"), None) if search_root.exists() else None
    if match is None:
        raise FileNotFoundError(
            f"Optional reference dataset 'ai4i2020.csv' not found under '{search_root}'. "
            "Place the UCI AI4I 2020 CSV under data_engine/datasets/raw/ before running "
            "data_engine.preprocess, or use data_engine.generate_data for synthetic generation."
        )
    return match


AI4I_CSV: Path | None = next(RAW_DIR.rglob("ai4i2020.csv"), None) if RAW_DIR.exists() else None

# ---------------------------------------------------------------------------
# Generation settings
# ---------------------------------------------------------------------------
SEED = 42
HISTORY_START = datetime(2026, 11, 1, 0, 0, 0, tzinfo=timezone.utc)
MACHINE_STEP_MINUTES = 5
MACHINE_STEPS_PER_MACHINE = 900  # 9 machines * 900 * 5 min ≈ 8100 rows (~3.1 days)

MACHINE_HISTORY_CSV = PROCESSED_DIR / "machine_history.csv"
INVENTORY_CSV = PROCESSED_DIR / "inventory_data.csv"
WORKFORCE_CSV = PROCESSED_DIR / "workforce_data.csv"
PRODUCTION_CSV = PROCESSED_DIR / "production_data.csv"
QUALITY_CSV = PROCESSED_DIR / "quality_data.csv"
MAINTENANCE_CSV = PROCESSED_DIR / "maintenance_data.csv"
CUSTOMER_ORDERS_CSV = PROCESSED_DIR / "customer_orders.csv"
SIMULATION_EVENTS_CSV = PROCESSED_DIR / "simulation_events.csv"

DATASET_FILES = {
    "machine_history": MACHINE_HISTORY_CSV,
    "inventory_data": INVENTORY_CSV,
    "workforce_data": WORKFORCE_CSV,
    "production_data": PRODUCTION_CSV,
    "quality_data": QUALITY_CSV,
    "maintenance_data": MAINTENANCE_CSV,
    "customer_orders": CUSTOMER_ORDERS_CSV,
}

# ---------------------------------------------------------------------------
# Domain mappings (aligned with shared.constants — do not diverge)
# ---------------------------------------------------------------------------
# Each raw material is consumed primarily by one production line.
MATERIAL_LINE_MAP = {
    "MAT-STEEL": "LINE-A",
    "MAT-POLYMER": "LINE-B",
    "MAT-ELECTRONICS": "LINE-C",
}

MATERIAL_NAMES = {
    "MAT-STEEL": "Cold-Rolled Steel Coil",
    "MAT-POLYMER": "ABS Polymer Resin",
    "MAT-ELECTRONICS": "PCB Assembly Kit",
}

SUPPLIER_IDS = ("SUP-01", "SUP-02", "SUP-03")

DEPARTMENTS = ("Machine Operator", "Maintenance Technician", "Quality Inspector")
SKILL_CATEGORIES = {
    "Machine Operator": ("CNC", "Assembly", "Packaging"),
    "Maintenance Technician": ("Hydraulics", "Electrical", "Mechanical"),
    "Quality Inspector": ("Metrology", "Visual Inspection", "NDT"),
}

PRODUCTION_STATUSES = ("NORMAL", "DEGRADED", "DOWN", "MAINTENANCE")
QUALITY_STATUSES = ("NORMAL", "WARNING", "CRITICAL")
ORDER_STATUSES = ("PENDING", "IN_PROGRESS", "DELAYED", "COMPLETED", "CANCELLED")
MAINTENANCE_TYPES = ("PREVENTIVE", "CORRECTIVE")
MAINTENANCE_STATUSES = ("SCHEDULED", "COMPLETED", "OVERDUE", "IN_PROGRESS")
