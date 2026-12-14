"""Backend-ready data loader for the Cognis data engine.

Reads the processed CSV datasets and exposes simple accessor functions that
return JSON-serializable Python structures (lists of dicts / plain dicts).
Timestamps are normalized to ISO-8601 UTC strings.

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from data_engine import config
from shared.constants import MACHINE_IDS, PRODUCTION_LINE_IDS

_TIMESTAMP_COLS = {"timestamp", "attendance_date", "maintenance_date",
                   "order_date", "delivery_deadline", "next_maintenance_due"}


def _read(name: str) -> pd.DataFrame:
    """Read a processed dataset, returning an empty frame if absent."""
    path = config.DATASET_FILES[name]
    if not Path(path).exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _json_safe(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert a DataFrame to a JSON-serializable list of records."""
    if df.empty:
        return []
    out = df.copy()
    for col in out.columns:
        if col in _TIMESTAMP_COLS:
            out[col] = pd.to_datetime(out[col], errors="coerce", utc=True).dt.strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        elif pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].round(4)
    return out.to_dict(orient="records")


def get_machine_data(limit: int | None = None) -> list[dict[str, Any]]:
    """Return machine telemetry rows (latest ``limit`` rows if given)."""
    df = _read("machine_history")
    if limit:
        df = df.tail(limit)
    return _json_safe(df)


def get_inventory_data() -> list[dict[str, Any]]:
    """Return the latest inventory snapshot per material."""
    df = _read("inventory_data")
    if df.empty:
        return []
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    latest = df.sort_values("timestamp").groupby("material_id").tail(1)
    return _json_safe(latest)


def get_workforce_data() -> list[dict[str, Any]]:
    """Return attendance records for the most recent attendance date."""
    df = _read("workforce_data")
    if df.empty:
        return []
    latest_date = df["attendance_date"].max()
    return _json_safe(df[df["attendance_date"] == latest_date])


def get_production_data() -> list[dict[str, Any]]:
    """Return the latest production record per production line."""
    df = _read("production_data")
    if df.empty:
        return []
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    latest = df.sort_values("timestamp").groupby("production_line_id").tail(1)
    return _json_safe(latest)


def get_quality_data() -> list[dict[str, Any]]:
    """Return the latest quality inspection per machine."""
    df = _read("quality_data")
    if df.empty:
        return []
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    latest = df.sort_values("timestamp").groupby("machine_id").tail(1)
    return _json_safe(latest)


def get_maintenance_data() -> list[dict[str, Any]]:
    """Return all maintenance records (open/overdue first is handled by callers)."""
    return _json_safe(_read("maintenance_data"))


def get_customer_orders(status: str | None = None) -> list[dict[str, Any]]:
    """Return customer orders, optionally filtered by order_status."""
    df = _read("customer_orders")
    if status:
        df = df[df["order_status"].str.upper() == status.upper()]
    return _json_safe(df)


def get_latest_plant_data() -> dict[str, Any]:
    """Return the latest operational state of all seven data categories.

    Structure::

        {
            "generated_at": <ISO-8601 UTC>,
            "machine_history":   {"count": int, "latest_per_machine": [...]},
            "inventory_data":    [...],
            "workforce_data":    [...],
            "production_data":   [...],
            "quality_data":      [...],
            "maintenance_data":  [...],
            "customer_orders":   [...],
        }

    Everything is JSON-serializable (``json.dumps`` safe).
    """
    machine_df = _read("machine_history")
    latest_machines: list[dict[str, Any]] = []
    if not machine_df.empty:
        machine_df["timestamp"] = pd.to_datetime(machine_df["timestamp"], utc=True)
        latest = machine_df.sort_values("timestamp").groupby("machine_id").tail(1)
        latest_machines = _json_safe(latest)

    return {
        "generated_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
        "machine_history": {
            "count": int(len(machine_df)),
            "machines": len(MACHINE_IDS),
            "latest_per_machine": latest_machines,
        },
        "inventory_data": get_inventory_data(),
        "workforce_data": get_workforce_data(),
        "production_data": get_production_data(),
        "quality_data": get_quality_data(),
        "maintenance_data": get_maintenance_data(),
        "customer_orders": get_customer_orders(),
    }


def get_active_disruptions() -> dict[str, Any]:
    """Convenience summary of current disruption indicators across datasets."""
    prod = _read("production_data")
    quality = _read("quality_data")
    inventory = get_inventory_data()
    orders = get_customer_orders()

    disrupted_lines = (
        prod.loc[prod["production_status"].isin(["DOWN", "DEGRADED"]),
                 "production_line_id"].unique().tolist()
        if not prod.empty else []
    )
    critical_quality = (
        quality.loc[quality["quality_status"] == "CRITICAL", "machine_id"].unique().tolist()
        if not quality.empty else []
    )
    low_stock = [
        {"material_id": r["material_id"], "status": r["inventory_status"]}
        for r in inventory if r.get("inventory_status") in {"LOW", "CRITICAL"}
    ]
    delayed_orders = [r["order_id"] for r in orders if r.get("order_status") == "DELAYED"]

    return {
        "disrupted_production_lines": disrupted_lines,
        "critical_quality_machines": critical_quality,
        "low_stock_materials": low_stock,
        "delayed_orders": delayed_orders,
        "all_lines": list(PRODUCTION_LINE_IDS),
    }
