"""Configurable risk thresholds and severity classification policies for Cognis.

Separates:
1. Synthetic ML model failure-score bands (anchored on the validation-selected
   threshold in ``metadata.json``; scores are uncalibrated synthetic model estimates).
2. Isolation Forest raw decision-score bands (negative scores indicate anomalies;
   never treated as failure probabilities).
3. Deterministic operational risk thresholds for material, workforce, and quality.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

from dataclasses import dataclass

from shared.enums import RiskLevel


@dataclass(frozen=True)
class RiskPolicyConfig:
    """Configurable thresholds for ML and deterministic operational risk classification."""

    # Random Forest probability severity bands above the metadata threshold
    rf_high_floor: float = 0.55
    rf_critical_floor: float = 0.75

    # Isolation Forest raw decision_function severity bands (< 0 is anomalous)
    if_high_score_ceiling: float = -0.08
    if_critical_score_ceiling: float = -0.16

    # Material shortage deterministic thresholds
    material_critical_exhaustion_hours: float = 1.0
    material_high_exhaustion_hours: float = 3.0

    # Workforce shortage capacity-reduction thresholds (deficit / required)
    workforce_high_reduction_ratio: float = 0.20
    workforce_critical_reduction_ratio: float = 0.40

    # Quality deviation defect_rate ratio thresholds (0.0 - 1.0)
    quality_acceptable_defect_rate: float = 0.03
    quality_high_defect_rate: float = 0.05
    quality_critical_defect_rate: float = 0.08


DEFAULT_RISK_POLICY = RiskPolicyConfig()

RISK_SEVERITY_ORDER: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}


def max_risk_level(a: RiskLevel, b: RiskLevel) -> RiskLevel:
    """Return the higher-severity ``RiskLevel`` between two levels."""
    return a if RISK_SEVERITY_ORDER[a] >= RISK_SEVERITY_ORDER[b] else b


def classify_failure_probability(
    probability: float,
    activation_threshold: float,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
) -> RiskLevel:
    """Classify an estimated Random Forest probability relative to the trained threshold.

    - ``probability < activation_threshold`` -> ``LOW`` (below alert threshold)
    - ``activation_threshold <= probability < high_cut`` -> ``MEDIUM``
    - ``high_cut <= probability < critical_cut`` -> ``HIGH``
    - ``probability >= critical_cut`` -> ``CRITICAL``
    """
    high_cut = max(activation_threshold + 0.15, policy.rf_high_floor)
    critical_cut = max(high_cut + 0.15, policy.rf_critical_floor)
    critical_cut = min(critical_cut, 0.95)
    high_cut = min(high_cut, critical_cut - 0.05)

    if probability < activation_threshold:
        return RiskLevel.LOW
    if probability < high_cut:
        return RiskLevel.MEDIUM
    if probability < critical_cut:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL


def classify_anomaly_score(
    decision_score: float,
    predicted_label: int,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
) -> RiskLevel:
    """Classify an Isolation Forest raw decision score (negative = anomalous)."""
    if decision_score >= 0.0 and predicted_label == 1:
        return RiskLevel.LOW
    if decision_score < policy.if_critical_score_ceiling:
        return RiskLevel.CRITICAL
    if decision_score < policy.if_high_score_ceiling:
        return RiskLevel.HIGH
    return RiskLevel.MEDIUM
