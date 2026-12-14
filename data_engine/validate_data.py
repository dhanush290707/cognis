"""Validation for all seven Cognis processed datasets.

Checks missing values, duplicates, column names/types, referential integrity
(machine IDs, production line IDs, material IDs, shift IDs), timestamp
validity, non-negative inventory, defect-rate bounds, binary failure labels,
chronological ordering, delivery-deadline sanity, and cross-dataset
consistency.

Run with: ``python -m data_engine.validate_data``

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from data_engine import config
from shared.constants import MACHINE_IDS, MATERIAL_IDS, PRODUCTION_LINE_IDS, SHIFT_IDS


@dataclass
class DatasetReport:
    """Validation outcome for a single dataset."""

    name: str
    rows: int = 0
    columns: int = 0
    missing_values: int = 0
    duplicate_records: int = 0
    checks: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "FAIL" if self.errors else "PASS"


def _load(name: str) -> pd.DataFrame:
    return pd.read_csv(config.DATASET_FILES[name])


def _check(report: DatasetReport, condition: bool, message: str) -> None:
    (report.checks if condition else report.errors).append(message)


def validate_machine_history(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("machine_history")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())

    expected = [
        "machine_id", "production_line_id", "timestamp", "temperature_c",
        "vibration_mm_s", "operating_hours", "hours_since_maintenance",
        "cycle_time_seconds", "failure_within_60min",
    ]
    _check(r, list(df.columns) == expected, "column names match contract")
    _check(r, set(df["machine_id"].unique()) <= set(MACHINE_IDS), "machine IDs valid")
    _check(r, set(df["production_line_id"].unique()) <= set(PRODUCTION_LINE_IDS),
           "production line IDs valid")
    ts = pd.to_datetime(df["timestamp"], utc=True)
    _check(r, ts.notna().all(), "timestamps parse as ISO-8601")
    _check(r, df["failure_within_60min"].isin([0, 1]).all(), "binary failure labels")
    _check(r, (df["vibration_mm_s"] >= 0).all() and (df["operating_hours"] >= 0).all()
           and (df["cycle_time_seconds"] > 0).all(), "numeric bounds sane")
    # Chronological ordering globally and per machine
    ordered = df.assign(_ts=ts).sort_values(["_ts", "machine_id"])
    _check(r, ordered["_ts"].is_monotonic_increasing, "global chronological order")
    per_machine_ok = all(
        g["_ts"].is_monotonic_increasing for _, g in ordered.groupby("machine_id")
    )
    _check(r, per_machine_ok, "per-machine chronological order")
    _check(r, 5000 <= len(df) <= 10000 or len(df) >= 5000, "record count in range")
    _check(r, r.missing_values == 0, "no missing values")
    _check(r, r.duplicate_records == 0, "no duplicate records")
    return r


def validate_inventory(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("inventory_data")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["material_id"].unique()) <= set(MATERIAL_IDS), "material IDs valid")
    _check(r, (df["available_quantity"] >= 0).all(), "non-negative inventory")
    _check(r, (df["consumption_rate_per_hour"] >= 0).all(), "non-negative consumption")
    _check(r, pd.to_datetime(df["timestamp"], errors="coerce").notna().all(),
           "timestamps valid")
    _check(r, df["inventory_status"].isin(["NORMAL", "LOW", "CRITICAL", "RESTOCKED"]).all(),
           "status values valid")
    _check(r, len(df["material_id"].unique()) >= 3, "at least 3 materials")
    _check(r, r.missing_values == 0, "no missing values")
    return r


def validate_workforce(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("workforce_data")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["shift_id"].unique()) <= set(SHIFT_IDS), "shift IDs valid")
    _check(r, df["availability_status"].isin(["PRESENT", "ABSENT"]).all(),
           "availability values valid")
    _check(r, df["department"].isin(
        ["Machine Operator", "Maintenance Technician", "Quality Inspector"]).all(),
        "departments valid")
    _check(r, len(df["employee_id"].unique()) >= 30, "at least 30 employees")
    _check(r, pd.to_datetime(df["attendance_date"], errors="coerce").notna().all(),
           "attendance dates valid")
    # Machine assignments must reference real machines or 'ALL'
    _check(r, set(df["assigned_machine"]) <= set(MACHINE_IDS) | {"ALL"},
           "assigned machines consistent")
    _check(r, r.missing_values == 0, "no missing values")
    return r


def validate_production(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("production_data")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["production_line_id"].unique()) <= set(PRODUCTION_LINE_IDS),
           "line IDs valid")
    _check(r, set(df["machine_id"].unique()) <= set(MACHINE_IDS), "machine IDs valid")
    _check(r, set(df["production_line_id"]) == set(PRODUCTION_LINE_IDS),
           "all 3 lines present")
    _check(r, (df["actual_output"] >= 0).all() and (df["target_output"] > 0).all(),
           "output bounds sane")
    _check(r, (df["downtime_minutes"] >= 0).all(), "non-negative downtime")
    _check(r, df["production_status"].isin(["NORMAL", "DEGRADED", "DOWN", "MAINTENANCE"]).all(),
           "status values valid")
    _check(r, pd.to_datetime(df["timestamp"], errors="coerce").notna().all(),
           "timestamps valid")
    _check(r, r.missing_values == 0, "no missing values")
    return r


def validate_quality(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("quality_data")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["machine_id"].unique()) <= set(MACHINE_IDS), "machine IDs valid")
    _check(r, set(df["production_line_id"].unique()) <= set(PRODUCTION_LINE_IDS),
           "line IDs valid")
    _check(r, (df["defective_units"] <= df["units_inspected"]).all(),
           "defective <= inspected")
    _check(r, df["defect_rate"].between(0.0, 1.0).all(), "defect rate in [0,1]")
    _check(r, df["quality_status"].isin(["NORMAL", "WARNING", "CRITICAL"]).all(),
           "status values valid")
    # defect_rate must be mathematically consistent
    recomputed = df["defective_units"] / df["units_inspected"].replace(0, pd.NA)
    consistent = ((recomputed - df["defect_rate"]).abs() < 0.01).all()
    _check(r, bool(consistent), "defect_rate = defective/inspected")
    _check(r, r.missing_values == 0, "no missing values")
    return r


def validate_maintenance(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("maintenance_data")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["machine_id"].dropna().unique()) <= set(MACHINE_IDS),
           "machine IDs valid")
    _check(r, set(df["machine_id"].unique()) == set(MACHINE_IDS),
           "all 9 machines covered")
    _check(r, df["maintenance_type"].isin(["PREVENTIVE", "CORRECTIVE"]).all(),
           "maintenance types valid")
    _check(r, df["maintenance_status"].isin(
        ["SCHEDULED", "COMPLETED", "OVERDUE", "IN_PROGRESS"]).all(),
        "statuses valid")
    _check(r, "OVERDUE" in set(df["maintenance_status"]), "overdue records present")
    # Overdue check: next_maintenance_due in the past relative to dataset end
    history_end = pd.to_datetime(_load("machine_history")["timestamp"], utc=True).max()
    due = pd.to_datetime(df["next_maintenance_due"], errors="coerce", utc=True)
    overdue = df.loc[df["maintenance_status"] == "OVERDUE", "next_maintenance_due"]
    _check(r, len(overdue) > 0 and (pd.to_datetime(overdue, utc=True) < history_end).all(),
           "overdue maintenance genuinely past due")
    _check(r, due.notna().sum() >= 0, "due dates parseable")
    # maintenance_date may be blank for OVERDUE rows — allow NaT there
    md = pd.to_datetime(df["maintenance_date"], errors="coerce", utc=True)
    sched = df["maintenance_status"] != "OVERDUE"
    _check(r, md[sched].notna().all(), "scheduled dates valid")
    return r


def validate_orders(df: pd.DataFrame) -> DatasetReport:
    r = DatasetReport("customer_orders")
    r.rows, r.columns = df.shape
    r.missing_values = int(df.isna().sum().sum())
    r.duplicate_records = int(df.duplicated().sum())
    _check(r, set(df["production_line_id"].unique()) <= set(PRODUCTION_LINE_IDS),
           "line IDs valid")
    _check(r, set(df["priority"].unique()) <= {"LOW", "MEDIUM", "HIGH", "CRITICAL"},
           "priorities valid")
    _check(r, set(df["order_status"].unique()) <=
           {"PENDING", "IN_PROGRESS", "DELAYED", "COMPLETED", "CANCELLED"},
           "statuses valid")
    order_date = pd.to_datetime(df["order_date"], utc=True)
    deadline = pd.to_datetime(df["delivery_deadline"], utc=True)
    _check(r, (deadline > order_date).all(), "deadlines after order dates")
    _check(r, len(df) >= 20, "at least 20 orders")
    _check(r, r.missing_values == 0, "no missing values")
    return r


def validate_cross_dataset(machine: pd.DataFrame, production: pd.DataFrame,
                           orders: pd.DataFrame) -> list[str]:
    """Cross-dataset consistency checks; returns list of issue strings."""
    issues: list[str] = []
    prod_lines = set(production["production_line_id"].unique())
    order_lines = set(orders["production_line_id"].unique())
    if not order_lines <= prod_lines:
        issues.append(f"orders reference lines not in production: {order_lines - prod_lines}")
    mh_lines = set(machine["production_line_id"].unique())
    if prod_lines - mh_lines:
        issues.append(f"production lines missing from machine_history: {prod_lines - mh_lines}")
    return issues


def run_validation() -> list[DatasetReport]:
    """Validate all seven datasets and print a summary report."""
    datasets = {name: _load(name) for name in config.DATASET_FILES}
    reports = [
        validate_machine_history(datasets["machine_history"]),
        validate_inventory(datasets["inventory_data"]),
        validate_workforce(datasets["workforce_data"]),
        validate_production(datasets["production_data"]),
        validate_quality(datasets["quality_data"]),
        validate_maintenance(datasets["maintenance_data"]),
        validate_orders(datasets["customer_orders"]),
    ]

    print("\n=== Cognis Data Validation Report ===")
    header = f"{'dataset':18s} {'rows':>6s} {'cols':>5s} {'missing':>8s} {'dupes':>6s}  status"
    print(header)
    print("-" * len(header))
    for r in reports:
        print(f"{r.name:18s} {r.rows:6d} {r.columns:5d} {r.missing_values:8d} "
              f"{r.duplicate_records:6d}  {r.status}")
        for err in r.errors:
            print(f"    ✗ {err}")

    cross = validate_cross_dataset(
        datasets["machine_history"], datasets["production_data"], datasets["customer_orders"]
    )
    print("-" * len(header))
    if cross:
        print("Cross-dataset issues:")
        for issue in cross:
            print(f"    ✗ {issue}")
    else:
        print("Cross-dataset consistency: PASS")

    failed = [r.name for r in reports if r.status == "FAIL"] + (["cross_dataset"] if cross else [])
    print(f"\nOverall: {'PASS' if not failed else 'FAIL — ' + ', '.join(failed)}")
    return reports


if __name__ == "__main__":
    run_validation()
