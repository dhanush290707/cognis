"""Tests for synthetic chronological machine history dataset generation."""

import pandas as pd

from data_engine.generate_data import generate_training_data
from shared.constants import MACHINE_HISTORY_COLUMNS, MACHINE_IDS, PRODUCTION_LINE_IDS
from shared.enums import MachineStatus
from shared.schemas import MachineReading


def test_generate_training_data_contract(tmp_path):
    """Verify generated CSV columns, chronological ordering, target balance, and reproducibility."""
    out_a = generate_training_data(num_records=5400, seed=123, output_path=tmp_path / "a.csv")
    out_b = generate_training_data(num_records=5400, seed=123, output_path=tmp_path / "b.csv")

    assert out_a.exists()
    df_a = pd.read_csv(out_a)
    df_b = pd.read_csv(out_b)
    pd.testing.assert_frame_equal(df_a, df_b)

    assert list(df_a.columns) == list(MACHINE_HISTORY_COLUMNS)
    assert len(df_a) == 5400
    assert set(df_a["machine_id"].unique()) == set(MACHINE_IDS)
    assert set(df_a["production_line_id"].unique()) == set(PRODUCTION_LINE_IDS)
    assert set(df_a["failure_within_60min"].unique()).issubset({0, 1})
    assert 0.01 <= df_a["failure_within_60min"].mean() <= 0.25

    assert pd.to_datetime(df_a["timestamp"]).is_monotonic_increasing
    for _, group in df_a.groupby("machine_id"):
        assert pd.to_datetime(group["timestamp"]).is_monotonic_increasing

    # Verify rows conform to shared MachineReading field types and bounds
    for row in df_a.head(20).to_dict(orient="records"):
        MachineReading(
            machine_id=row["machine_id"],
            production_line_id=row["production_line_id"],
            timestamp=row["timestamp"],
            temperature_c=row["temperature_c"],
            vibration_mm_s=row["vibration_mm_s"],
            operating_hours=row["operating_hours"],
            hours_since_maintenance=row["hours_since_maintenance"],
            cycle_time_seconds=row["cycle_time_seconds"],
            machine_status=MachineStatus.OPERATIONAL,
        )
