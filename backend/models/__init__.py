"""SQLAlchemy ORM models and persistence helpers for the backend."""

from backend.models.database_models import (
    Base,
    DisruptionAlertRecord,
    InterventionApprovalRecord,
    PlantSnapshotRecord,
    ScenarioEventRecord,
    get_alert_record,
    get_intervention_history,
    get_latest_scenario_epochs_by_entity,
    get_latest_snapshot_record,
    list_alert_records,
    record_intervention_approval,
    record_scenario_event,
    save_snapshot_record,
    update_alert_recommendation,
    update_alert_status,
    upsert_alert_records,
)

__all__ = [
    "Base",
    "DisruptionAlertRecord",
    "InterventionApprovalRecord",
    "PlantSnapshotRecord",
    "ScenarioEventRecord",
    "get_alert_record",
    "get_intervention_history",
    "get_latest_scenario_epochs_by_entity",
    "get_latest_snapshot_record",
    "list_alert_records",
    "record_intervention_approval",
    "record_scenario_event",
    "save_snapshot_record",
    "update_alert_recommendation",
    "update_alert_status",
    "upsert_alert_records",
]
