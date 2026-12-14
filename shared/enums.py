"""Shared enums for PlantPulse AI."""

from enum import Enum


class DisruptionType(str, Enum):
    """Supported manufacturing disruption categories."""

    MACHINE_FAILURE = "machine_failure"
    MATERIAL_SHORTAGE = "material_shortage"
    WORKFORCE_SHORTAGE = "workforce_shortage"
    QUALITY_DEVIATION = "quality_deviation"


class RiskLevel(str, Enum):
    """Risk and urgency classification levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MachineStatus(str, Enum):
    """Operational state of a manufacturing machine."""

    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    DOWN = "down"
    MAINTENANCE = "maintenance"


class AlertStatus(str, Enum):
    """Lifecycle status of a disruption alert."""

    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    APPROVED = "approved"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ScenarioType(str, Enum):
    """Supported simulated disruption injection scenarios."""

    MACHINE_DEGRADATION = "machine_degradation"
    MATERIAL_SHORTAGE = "material_shortage"
    WORKFORCE_SHORTAGE = "workforce_shortage"
    QUALITY_DEVIATION = "quality_deviation"


class OrderPriority(str, Enum):
    """Customer order priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
