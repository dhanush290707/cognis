"""Data preprocessing for the Cognis data engine.

Loads the raw UCI AI4I 2020 Predictive Maintenance dataset, inspects and
cleans it, and regenerates the processed machine-history dataset calibrated
against the AI4I operating envelopes.

The AI4I dataset does NOT contain the requested chronological sensor fields
(temperature_c, vibration_mm_s, cycle_time_seconds, failure_within_60min), so
machine_history.csv is generated synthetically — AI4I is used strictly as a
reference for realistic machine characteristics, and its original failure
labels are preserved inside the raw file (never overwritten).

Run with: ``python -m data_engine.preprocess``

Owned by: Member 2 — Data Engine.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from data_engine import config
from data_engine.generate_data import generate_machine_history


def load_ai4i_dataset(path: str | Path | None = None) -> pd.DataFrame:
    """Load the raw AI4I 2020 predictive maintenance CSV."""
    csv_path = Path(path) if path else config.get_ai4i_csv()
    # The file has a UTF-8 BOM; pandas handles it via utf-8-sig
    return pd.read_csv(csv_path, encoding="utf-8-sig")


def inspect_ai4i(df: pd.DataFrame) -> dict[str, object]:
    """Return a summary of columns, dtypes, missing values, and duplicates."""
    return {
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "dtypes": df.dtypes.astype(str).to_dict(),
        "missing_values": {k: int(v) for k, v in df.isna().sum().items() if v > 0},
        "duplicate_rows": int(df.duplicated().sum()),
        "machine_failure_label_counts": (
            df["Machine failure"].value_counts().to_dict()
            if "Machine failure" in df.columns
            else {}
        ),
    }


def clean_ai4i(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the AI4I frame: drop exact duplicates and fill missing numerics.

    The cleaned frame is used only for reference statistics; the raw CSV on
    disk is never modified.
    """
    cleaned = df.drop_duplicates().copy()
    numeric_cols = cleaned.select_dtypes(include="number").columns
    cleaned[numeric_cols] = cleaned[numeric_cols].fillna(cleaned[numeric_cols].median())
    return cleaned


def ai4i_reference_ranges(df: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Derive plausible sensor envelopes from AI4I for documentation purposes."""
    ranges: dict[str, tuple[float, float]] = {}
    for col in df.columns:
        if df[col].dtype.kind in "fi":
            ranges[col] = (float(df[col].min()), float(df[col].max()))
    return ranges


def preprocess_ai4i(output_dir: str | Path | None = None) -> Path:
    """Clean the AI4I dataset and persist a processed copy.

    Never overwrites the raw source. Returns the path of the cleaned CSV.
    """
    df = load_ai4i_dataset()
    cleaned = clean_ai4i(df)

    out_dir = Path(output_dir) if output_dir else config.PROCESSED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "ai4i2020_cleaned.csv"
    cleaned.to_csv(out_path, index=False)
    return out_path


def run_preprocessing() -> dict[str, object]:
    """Full preprocessing pipeline: inspect, clean, regenerate machine history."""
    ai4i = load_ai4i_dataset()
    summary = inspect_ai4i(ai4i)
    print("=== AI4I 2020 Reference Dataset ===")
    print(f"Rows: {summary['rows']}, Columns: {summary['columns']}")
    print(f"Missing values: {summary['missing_values'] or 'none'}")
    print(f"Duplicate rows: {summary['duplicate_rows']}")
    print(f"Machine failure labels: {summary['machine_failure_label_counts']}")

    cleaned_path = preprocess_ai4i()
    print(f"Cleaned AI4I copy -> {cleaned_path}")

    # Regenerate chronological machine history calibrated on AI4I envelopes
    history_path = generate_machine_history()
    print(f"Machine history -> {history_path}")

    return {"ai4i": summary, "cleaned_path": str(cleaned_path), "history_path": str(history_path)}


if __name__ == "__main__":
    run_preprocessing()
