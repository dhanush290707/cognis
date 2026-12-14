"""Deterministic, explainable operational risk detection for Cognis.

Covers non-machine operational disruption categories:
1. Material shortage (inventory exhaustion vs. replenishment ETA and supply gap)
2. Workforce shortage (worker deficit, availability ratio, capacity reduction)
3. Quality deviation (defect rate exceedance, rejected units, causal defect trend)

Conventions & Guarantees:
- Deterministic risk detections set ``probability=None`` and ``anomaly_score=None``
  because they are rule-based operational calculations, never ML probabilities.
- Quality ``defect_rate`` follows ``shared/schemas.py`` conventions: ratio in ``[0.0, 1.0]``.
- Historical quality trends are computed strictly from past readings (``ts <= t``)
  and reported as unavailable rather than fabricated when history is absent.

Owned by: Member 1 — AI/ML Engine.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime

import numpy as np

from ai_engine.risk_config import DEFAULT_RISK_POLICY, RiskPolicyConfig
from shared.constants import DEFAULT_PREDICTION_WINDOW_MINUTES
from shared.enums import DisruptionType, RiskLevel
from shared.schemas import (
    InventoryStatus,
    PlantSnapshot,
    PredictionResult,
    QualityReading,
    WorkforceStatus,
)


def detect_material_shortages(
    inventory: Sequence[InventoryStatus],
    timestamp: datetime,
    *,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_low_risk: bool = False,
) -> list[PredictionResult]:
    """Evaluate raw material inventory for deterministic stockout risks."""
    results: list[PredictionResult] = []

    for item in inventory:
        avail = float(item.available_quantity)
        cons = float(item.hourly_consumption)
        eta = float(item.replenishment_eta_hours)
        min_level = float(item.minimum_stock_level)

        if cons <= 0.0:
            hours_to_exhaustion = 0.0 if avail <= 0.0 else math.inf
            hours_to_min_breach = 0.0 if avail <= min_level else math.inf
            gap_hours = eta if avail <= 0.0 else 0.0
            gap_units = max(0.0, min_level - avail) if avail <= 0.0 else 0.0

            if avail <= 0.0:
                risk_level = RiskLevel.CRITICAL
                factors = [
                    f"Material {item.material_id} on {item.production_line_id} is depleted (0.0 units available)",
                    f"Zero current consumption reported; replenishment ETA is {eta:.1f}h",
                    f"Minimum safety stock level is {min_level:.1f} units",
                ]
            else:
                risk_level = RiskLevel.LOW
                factors = [
                    f"Zero hourly consumption on {item.material_id} ({avail:.1f} units available, safety min {min_level:.1f})",
                ]
            horizon_min = DEFAULT_PREDICTION_WINDOW_MINUTES
        else:
            hours_to_exhaustion = max(0.0, avail) / cons
            hours_to_min_breach = max(0.0, avail - min_level) / cons
            gap_hours = max(0.0, eta - hours_to_exhaustion)
            gap_units = gap_hours * cons

            if avail <= 0.0 or (
                gap_hours > 0.0 and hours_to_exhaustion <= policy.material_critical_exhaustion_hours
            ):
                risk_level = RiskLevel.CRITICAL
            elif gap_hours > 0.0 and hours_to_exhaustion <= policy.material_high_exhaustion_hours:
                risk_level = RiskLevel.HIGH
            elif gap_hours > 0.0 or (avail <= min_level and eta > 0.0):
                risk_level = RiskLevel.MEDIUM
            else:
                risk_level = RiskLevel.LOW

            horizon_min = max(
                1,
                min(1440, int(round(max(hours_to_exhaustion, 0.25) * 60.0))),
            )

            factors = [
                f"Estimated exhaustion in {hours_to_exhaustion:.2f}h vs replenishment ETA {eta:.2f}h ({item.production_line_id})",
                f"Time until safety minimum ({min_level:.1f}) breached: {hours_to_min_breach:.2f}h",
            ]
            if gap_hours > 0.0:
                factors.append(
                    f"Expected supply gap of {gap_hours:.2f}h (~{gap_units:.1f} units shortfall before restock)"
                )
            elif avail <= min_level:
                factors.append(
                    f"Current stock ({avail:.1f}) is already at/below safety minimum ({min_level:.1f})"
                )

        if risk_level == RiskLevel.LOW and not include_low_risk:
            continue

        results.append(
            PredictionResult(
                entity_id=item.material_id,
                disruption_type=DisruptionType.MATERIAL_SHORTAGE,
                probability=None,
                anomaly_score=None,
                prediction_window_minutes=horizon_min,
                risk_level=risk_level,
                contributing_factors=factors,
                timestamp=timestamp,
            )
        )

    return results


def detect_workforce_shortages(
    workforce: Sequence[WorkforceStatus],
    timestamp: datetime,
    *,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_low_risk: bool = False,
) -> list[PredictionResult]:
    """Evaluate shift staffing levels for deterministic capacity-shortage risks."""
    results: list[PredictionResult] = []

    for item in workforce:
        req = int(item.required_workers)
        avail = int(item.available_workers)
        deficit = max(0, req - avail)

        if req <= 0:
            availability_ratio = 1.0
            capacity_reduction = 0.0
            risk_level = RiskLevel.LOW
            factors = [
                f"Shift {item.shift_id} on {item.production_line_id} requires 0 workers (no deficit)",
            ]
        else:
            availability_ratio = min(1.0, max(0.0, avail / req))
            capacity_reduction = max(0.0, 1.0 - availability_ratio)

            if deficit == 0:
                risk_level = RiskLevel.LOW
            elif avail == 0 or capacity_reduction >= policy.workforce_critical_reduction_ratio:
                risk_level = RiskLevel.CRITICAL
            elif capacity_reduction >= policy.workforce_high_reduction_ratio:
                risk_level = RiskLevel.HIGH
            else:
                risk_level = RiskLevel.MEDIUM

            factors = [
                f"Worker deficit of {deficit} ({avail}/{req} available on {item.production_line_id})",
                f"Workforce availability ratio: {availability_ratio:.2%}",
                f"Estimated line capacity reduction: {capacity_reduction:.1%}",
            ]

        if risk_level == RiskLevel.LOW and not include_low_risk:
            continue

        results.append(
            PredictionResult(
                entity_id=item.shift_id,
                disruption_type=DisruptionType.WORKFORCE_SHORTAGE,
                probability=None,
                anomaly_score=None,
                prediction_window_minutes=DEFAULT_PREDICTION_WINDOW_MINUTES,
                risk_level=risk_level,
                contributing_factors=factors,
                timestamp=timestamp,
            )
        )

    return results


def _compute_quality_defect_trend_per_hour(
    current: QualityReading,
    historical_quality: Sequence[QualityReading] | None,
) -> float | None:
    """Compute causal OLS defect-rate trend (rate change per hour) if history >= 2."""
    if not historical_quality:
        return None

    relevant = [
        q
        for q in historical_quality
        if q.production_line_id == current.production_line_id
        and q.timestamp <= current.timestamp
    ]
    # Deduplicate by timestamp keeping current reading on collision
    by_ts = {q.timestamp: q for q in relevant}
    by_ts[current.timestamp] = current
    if len(by_ts) < 2:
        return None

    ordered = sorted(by_ts.values(), key=lambda q: q.timestamp)
    t0 = ordered[0].timestamp
    x_hours = np.array(
        [(q.timestamp - t0).total_seconds() / 3600.0 for q in ordered],
        dtype=np.float64,
    )
    y_rates = np.array([q.defect_rate for q in ordered], dtype=np.float64)

    dx = x_hours - float(x_hours.mean())
    denom = float(np.dot(dx, dx))
    if denom <= 1e-12:
        return None
    dy = y_rates - float(y_rates.mean())
    return float(np.dot(dx, dy) / denom)


def detect_quality_deviations(
    quality: Sequence[QualityReading],
    historical_quality: Sequence[QualityReading] | None = None,
    *,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_low_risk: bool = False,
) -> list[PredictionResult]:
    """Evaluate production-line inspection readings for deterministic quality risks."""
    if not quality:
        return []

    latest_by_line: dict[str, QualityReading] = {}
    for item in quality:
        prev = latest_by_line.get(item.production_line_id)
        if prev is None or item.timestamp >= prev.timestamp:
            latest_by_line[item.production_line_id] = item

    results: list[PredictionResult] = []
    acceptable = policy.quality_acceptable_defect_rate

    for item in latest_by_line.values():
        rate = float(item.defect_rate)
        diff = rate - acceptable

        if rate <= acceptable:
            risk_level = RiskLevel.LOW
        elif rate <= policy.quality_high_defect_rate:
            risk_level = RiskLevel.MEDIUM
        elif rate <= policy.quality_critical_defect_rate:
            risk_level = RiskLevel.HIGH
        else:
            risk_level = RiskLevel.CRITICAL

        if risk_level == RiskLevel.LOW and not include_low_risk:
            continue

        trend_per_hr = _compute_quality_defect_trend_per_hour(item, historical_quality)
        factors = [
            f"Current defect rate {rate:.2%} vs acceptable threshold {acceptable:.2%} "
            f"(exceedance: {diff:+.2%})",
            f"Rejected units: {item.rejected_units} of {item.inspected_units} inspected",
        ]
        if trend_per_hr is not None:
            factors.append(
                f"Recent defect-rate trend: {trend_per_hr:+.3%}/hour over available history"
            )
        else:
            factors.append(
                "Recent defect-rate trend unavailable (insufficient historical quality readings)"
            )

        results.append(
            PredictionResult(
                entity_id=item.production_line_id,
                disruption_type=DisruptionType.QUALITY_DEVIATION,
                probability=None,
                anomaly_score=None,
                prediction_window_minutes=DEFAULT_PREDICTION_WINDOW_MINUTES,
                risk_level=risk_level,
                contributing_factors=factors,
                timestamp=item.timestamp,
            )
        )

    return results


def detect_operational_risks(
    snapshot: PlantSnapshot,
    *,
    historical_quality: Sequence[QualityReading] | None = None,
    policy: RiskPolicyConfig = DEFAULT_RISK_POLICY,
    include_low_risk: bool = False,
) -> list[PredictionResult]:
    """Run deterministic material, workforce, and quality risk detection on a snapshot."""
    material_risks = detect_material_shortages(
        snapshot.inventory,
        snapshot.timestamp,
        policy=policy,
        include_low_risk=include_low_risk,
    )
    workforce_risks = detect_workforce_shortages(
        snapshot.workforce,
        snapshot.timestamp,
        policy=policy,
        include_low_risk=include_low_risk,
    )
    quality_risks = detect_quality_deviations(
        snapshot.quality,
        historical_quality=historical_quality,
        policy=policy,
        include_low_risk=include_low_risk,
    )
    return [*material_risks, *workforce_risks, *quality_risks]
