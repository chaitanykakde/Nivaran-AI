"""Holistic SLA / priority + breach-risk scoring.

Pure, deterministic functions (no DB, no clock side effects — "now" is injected)
so they are directly unit-testable. The score blends three signals:

  1. **SLA tightness** — the shorter the category ``sla_days`` relative to how
     long similar grievances historically took to resolve, the higher the risk.
  2. **Elapsed burn** — how much of the SLA window has already been consumed
     since ``submitted_at`` (breach risk rises as the deadline approaches).
  3. **Critical infrastructure** — a hard bump for water/power/health/road-type
     categories flagged by the caller.

The output ``priority`` is one of :class:`Urgency` values; ``breach_risk`` is a
0..1 float. Ordering is monotonic in each input so tests can assert it.
"""

from __future__ import annotations

from dataclasses import dataclass

try:  # keep importable even if contracts path is odd
    from nivaran_contracts import Urgency
except Exception:  # pragma: no cover
    from enum import StrEnum

    class Urgency(StrEnum):  # type: ignore[no-redef]
        LOW = "LOW"
        MEDIUM = "MEDIUM"
        HIGH = "HIGH"
        CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class SlaAssessment:
    priority: Urgency
    breach_risk: float  # 0..1
    predicted_sla_days: int
    score: float  # raw blended score (0..1), useful for ordering/debug

    def as_meta(self) -> dict:
        return {
            "priority": str(self.priority),
            "breach_risk": round(self.breach_risk, 4),
            "predicted_sla_days": self.predicted_sla_days,
            "score": round(self.score, 4),
        }


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _priority_from_score(score: float) -> Urgency:
    # Deterministic banding; higher score => higher urgency.
    if score >= 0.80:
        return Urgency.CRITICAL
    if score >= 0.55:
        return Urgency.HIGH
    if score >= 0.30:
        return Urgency.MEDIUM
    return Urgency.LOW


def score_sla(
    *,
    sla_days: int,
    elapsed_hours: float = 0.0,
    historical_resolution_days: float | None = None,
    critical_infrastructure: bool = False,
    base_priority: Urgency | str | None = None,
) -> SlaAssessment:
    """Compute priority + breach risk.

    Args:
        sla_days: category SLA window (smaller => tighter => higher priority).
        elapsed_hours: hours since submission (more elapsed => higher breach risk).
        historical_resolution_days: mean days similar grievances actually took;
            if it exceeds ``sla_days`` the category is chronically late => risk up.
        critical_infrastructure: hard bump for life-safety / core utilities.
        base_priority: optional floor from the intake urgency.
    """
    sla_days = max(1, int(sla_days))

    # 1. SLA tightness: 1-day SLA -> ~1.0, 30-day SLA -> ~0.0 (log-ish, bounded).
    tightness = _clamp(1.0 - (sla_days - 1) / 29.0)

    # 2. Elapsed burn: fraction of the SLA window consumed.
    sla_hours = sla_days * 24.0
    burn = _clamp(elapsed_hours / sla_hours)

    # 3. Historical lateness: resolution overrun ratio beyond the SLA.
    lateness = 0.0
    if historical_resolution_days is not None and historical_resolution_days > 0:
        lateness = _clamp((historical_resolution_days - sla_days) / sla_days)

    # Weighted blend; weights sum to 1 before the critical bump.
    score = 0.45 * tightness + 0.35 * burn + 0.20 * lateness
    if critical_infrastructure:
        score = _clamp(score + 0.30)

    # Honor an incoming priority floor (never downgrade a CRITICAL intake).
    priority = _priority_from_score(score)
    if base_priority is not None:
        floor = Urgency(str(base_priority))
        order = [Urgency.LOW, Urgency.MEDIUM, Urgency.HIGH, Urgency.CRITICAL]
        if order.index(floor) > order.index(priority):
            priority = floor

    # Breach risk emphasizes elapsed burn + lateness (how likely we miss the SLA).
    breach_risk = _clamp(0.6 * burn + 0.25 * lateness + 0.15 * tightness)
    if critical_infrastructure:
        breach_risk = _clamp(breach_risk + 0.15)

    predicted = int(round(historical_resolution_days)) if historical_resolution_days else sla_days

    return SlaAssessment(
        priority=priority,
        breach_risk=breach_risk,
        predicted_sla_days=max(1, predicted),
        score=score,
    )


__all__ = ["SlaAssessment", "score_sla", "Urgency"]
