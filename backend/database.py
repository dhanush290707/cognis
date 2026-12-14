"""SQLite database initialization and connection helpers.

Owned by: Member 4 — Backend.
"""

import sqlite3
from pathlib import Path

from backend.config import get_settings


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory enabled."""
    resolved_path = db_path or get_settings().database_path
    conn = sqlite3.connect(resolved_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> Path:
    """Initialize SQLite schema tables required by the PlantPulse AI backend."""
    resolved_path = Path(db_path or get_settings().database_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    with get_connection(str(resolved_path)) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS plant_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS disruption_alerts (
                alert_id TEXT PRIMARY KEY,
                entity_id TEXT NOT NULL,
                disruption_type TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS intervention_approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id TEXT NOT NULL,
                intervention_id TEXT NOT NULL,
                approved_by TEXT NOT NULL,
                notes TEXT,
                simulated_only INTEGER NOT NULL DEFAULT 1,
                approved_at TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS scenario_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scenario_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                severity REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()

    return resolved_path
