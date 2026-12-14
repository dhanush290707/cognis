"""SQLAlchemy ORM models and SQLite persistence helpers for PlantPulse AI / Cognis.

Owned by: Member 4 — Backend.
"""

from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import DateTime, Float, Integer, String, Text, desc, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from shared.enums import AlertStatus
from shared.schemas import AIRecommendation, DisruptionAlert, PlantSnapshot


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy ORM models."""


class PlantSnapshotRecord(Base):
    """Persisted operational snapshot of the manufacturing plant."""

    __tablename__ = "plant_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class DisruptionAlertRecord(Base):
    """Persisted disruption alert including prediction, business impact, and interventions."""

    __tablename__ = "disruption_alerts"

    alert_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    disruption_type: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class InterventionApprovalRecord(Base):
    """Audit log of simulated preventive intervention approvals."""

    __tablename__ = "intervention_approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    intervention_id: Mapped[str] = mapped_column(String(128), nullable=False)
    approved_by: Mapped[str] = mapped_column(String(128), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated_only: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approved_at: Mapped[str] = mapped_column(String(64), nullable=False)


class ScenarioEventRecord(Base):
    """Audit log of simulated disruption scenarios injected into plant state."""

    __tablename__ = "scenario_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Repository helper functions
# ---------------------------------------------------------------------------


def save_snapshot_record(session: Session, snapshot: PlantSnapshot) -> PlantSnapshotRecord:
    """Persist a PlantSnapshot JSON payload in SQLite."""
    record = PlantSnapshotRecord(
        timestamp=snapshot.timestamp.isoformat(),
        payload_json=snapshot.model_dump_json(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def get_latest_snapshot_record(session: Session) -> PlantSnapshot | None:
    """Return the most recently persisted PlantSnapshot, if any."""
    stmt = select(PlantSnapshotRecord).order_by(desc(PlantSnapshotRecord.id)).limit(1)
    record = session.execute(stmt).scalar_one_or_none()
    if record is None:
        return None
    return PlantSnapshot.model_validate_json(record.payload_json)


def upsert_alert_records(
    session: Session,
    alerts: Iterable[DisruptionAlert],
    preserve_existing_status: bool = True,
) -> list[DisruptionAlert]:
    """Insert or update DisruptionAlert records while optionally preserving approval status."""
    persisted: list[DisruptionAlert] = []
    for alert in alerts:
        existing = session.get(DisruptionAlertRecord, alert.alert_id)
        effective_alert = alert
        if existing is not None and preserve_existing_status:
            try:
                existing_status = AlertStatus(existing.status)
                if existing_status != AlertStatus.OPEN:
                    effective_alert = alert.model_copy(update={"status": existing_status})
            except ValueError:
                pass
            # Preserve existing recommendation if the incoming alert doesn't have one
            if effective_alert.recommendation is None:
                try:
                    prev_alert = DisruptionAlert.model_validate_json(existing.payload_json)
                    if prev_alert.recommendation is not None:
                        effective_alert = effective_alert.model_copy(
                            update={"recommendation": prev_alert.recommendation}
                        )
                except Exception:
                    pass

        payload_json = effective_alert.model_dump_json()
        if existing is None:
            session.add(
                DisruptionAlertRecord(
                    alert_id=effective_alert.alert_id,
                    entity_id=effective_alert.prediction.entity_id,
                    disruption_type=effective_alert.prediction.disruption_type.value,
                    risk_level=effective_alert.prediction.risk_level.value,
                    status=effective_alert.status.value,
                    payload_json=payload_json,
                    created_at=effective_alert.created_at.isoformat(),
                )
            )
        else:
            existing.entity_id = effective_alert.prediction.entity_id
            existing.disruption_type = effective_alert.prediction.disruption_type.value
            existing.risk_level = effective_alert.prediction.risk_level.value
            existing.status = effective_alert.status.value
            existing.payload_json = payload_json

        persisted.append(effective_alert)

    session.commit()
    return persisted


def list_alert_records(session: Session) -> list[DisruptionAlert]:
    """Return all stored DisruptionAlert records ordered newest first."""
    stmt = select(DisruptionAlertRecord).order_by(desc(DisruptionAlertRecord.created_at))
    records = session.execute(stmt).scalars().all()
    return [DisruptionAlert.model_validate_json(row.payload_json) for row in records]


def get_alert_record(session: Session, alert_id: str) -> DisruptionAlert | None:
    """Fetch a single DisruptionAlert by ID from SQLite."""
    row = session.get(DisruptionAlertRecord, alert_id)
    if row is None:
        return None
    return DisruptionAlert.model_validate_json(row.payload_json)


def update_alert_status(
    session: Session,
    alert_id: str,
    new_status: AlertStatus,
) -> DisruptionAlert | None:
    """Update the status of a persisted DisruptionAlert in SQLite."""
    row = session.get(DisruptionAlertRecord, alert_id)
    if row is None:
        return None
    alert = DisruptionAlert.model_validate_json(row.payload_json)
    updated = alert.model_copy(update={"status": new_status})
    row.status = new_status.value
    row.payload_json = updated.model_dump_json()
    session.commit()
    return updated


def update_alert_recommendation(
    session: Session,
    alert_id: str,
    recommendation: AIRecommendation,
) -> DisruptionAlert | None:
    """Attach or update an AIRecommendation on a persisted DisruptionAlert."""
    row = session.get(DisruptionAlertRecord, alert_id)
    if row is None:
        return None
    alert = DisruptionAlert.model_validate_json(row.payload_json)
    updated = alert.model_copy(update={"recommendation": recommendation})
    row.payload_json = updated.model_dump_json()
    session.commit()
    return updated


def record_intervention_approval(
    session: Session,
    alert_id: str,
    intervention_id: str,
    approved_by: str,
    notes: str | None,
    approved_at: datetime,
) -> InterventionApprovalRecord:
    """Persist a simulated intervention approval audit record."""
    record = InterventionApprovalRecord(
        alert_id=alert_id,
        intervention_id=intervention_id,
        approved_by=approved_by,
        notes=notes,
        simulated_only=1,
        approved_at=approved_at.isoformat(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def get_intervention_history(
    session: Session, alert_id: str | None = None
) -> list[InterventionApprovalRecord]:
    """Return recorded intervention approvals, optionally filtered by alert_id."""
    stmt = select(InterventionApprovalRecord).order_by(desc(InterventionApprovalRecord.id))
    if alert_id is not None:
        stmt = stmt.where(InterventionApprovalRecord.alert_id == alert_id)
    return list(session.execute(stmt).scalars().all())


def record_scenario_event(
    session: Session,
    scenario_type: str,
    entity_id: str,
    severity: float,
) -> ScenarioEventRecord:
    """Persist a simulated disruption scenario injection event."""
    record = ScenarioEventRecord(
        scenario_type=scenario_type,
        entity_id=entity_id,
        severity=severity,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def get_latest_scenario_epochs_by_entity(session: Session) -> dict[str, int]:
    """Return the latest scenario event ID (episode counter) per entity_id."""
    stmt = select(ScenarioEventRecord.entity_id, ScenarioEventRecord.id).order_by(
        ScenarioEventRecord.id
    )
    epochs: dict[str, int] = {}
    for entity_id, event_id in session.execute(stmt).all():
        epochs[entity_id] = int(event_id)
    return epochs
