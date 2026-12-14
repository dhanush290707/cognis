"""SQLite database initialization, raw connection, and SQLAlchemy session helpers.

Owned by: Member 4 — Backend.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings
from backend.models.database_models import Base

_ENGINES: dict[str, Engine] = {}


def _resolve_db_path(db_path: str | None = None) -> Path:
    return Path(db_path or get_settings().database_path).resolve()


def get_engine(db_path: str | None = None) -> Engine:
    """Return a SQLAlchemy Engine bound to the configured SQLite database file."""
    resolved = _resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    key = str(resolved)
    engine = _ENGINES.get(key)
    if engine is None:
        engine = create_engine(
            f"sqlite:///{resolved.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        _ENGINES[key] = engine
    return engine


@contextmanager
def get_session(db_path: str | None = None) -> Iterator[Session]:
    """Provide a transactional SQLAlchemy Session scoped to the current request/operation."""
    engine = get_engine(db_path)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a raw SQLite connection with Row factory enabled."""
    resolved_path = db_path or get_settings().database_path
    conn = sqlite3.connect(resolved_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> Path:
    """Initialize SQLite schema tables required by the Cognis / PlantPulse AI backend."""
    resolved_path = Path(db_path or get_settings().database_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    engine = get_engine(str(resolved_path))
    Base.metadata.create_all(bind=engine)

    return resolved_path
