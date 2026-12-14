"""Shared domain constants for Cognis."""

CURRENCY_CODE = "INR"
DEFAULT_PREDICTION_WINDOW_MINUTES = 60

# Proposed synthetic manufacturing environment topology
PRODUCTION_LINE_IDS = ("LINE-A", "LINE-B", "LINE-C")
MACHINE_IDS = (
    "M-A1",
    "M-A2",
    "M-A3",
    "M-B1",
    "M-B2",
    "M-B3",
    "M-C1",
    "M-C2",
    "M-C3",
)
MACHINE_LINE_MAP = {
    "M-A1": "LINE-A",
    "M-A2": "LINE-A",
    "M-A3": "LINE-A",
    "M-B1": "LINE-B",
    "M-B2": "LINE-B",
    "M-B3": "LINE-B",
    "M-C1": "LINE-C",
    "M-C2": "LINE-C",
    "M-C3": "LINE-C",
}
MATERIAL_IDS = ("MAT-STEEL", "MAT-POLYMER", "MAT-ELECTRONICS")
SHIFT_IDS = ("SHIFT-MORNING", "SHIFT-AFTERNOON", "SHIFT-NIGHT")
CUSTOMER_ORDER_IDS = ("ORD-101", "ORD-102", "ORD-103", "ORD-104", "ORD-105")

# Machine learning dataset contract
ML_TARGET_COLUMN = "failure_within_60min"
MACHINE_HISTORY_COLUMNS = (
    "machine_id",
    "production_line_id",
    "timestamp",
    "temperature_c",
    "vibration_mm_s",
    "operating_hours",
    "hours_since_maintenance",
    "cycle_time_seconds",
    "failure_within_60min",
)
ML_FEATURE_COLUMNS = (
    "temperature_c",
    "vibration_mm_s",
    "operating_hours",
    "hours_since_maintenance",
    "cycle_time_seconds",
    "defect_rate",
    "available_workers_ratio",
    "material_hours_remaining",
)

# API metadata
API_PREFIX = "/api"
APP_NAME = "Cognis"
APP_VERSION = "0.1.0"
