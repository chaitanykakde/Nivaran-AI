"""SLA scoring: deterministic monotonicity + banding."""

from __future__ import annotations

from sla import Urgency, score_sla


def test_tighter_sla_is_higher_priority_score():
    tight = score_sla(sla_days=1)
    loose = score_sla(sla_days=30)
    assert tight.score > loose.score


def test_critical_infrastructure_raises_score_and_breach_risk():
    base = score_sla(sla_days=7, elapsed_hours=24)
    crit = score_sla(sla_days=7, elapsed_hours=24, critical_infrastructure=True)
    assert crit.score > base.score
    assert crit.breach_risk >= base.breach_risk


def test_more_elapsed_time_raises_breach_risk_monotonically():
    early = score_sla(sla_days=10, elapsed_hours=0)
    mid = score_sla(sla_days=10, elapsed_hours=120)
    late = score_sla(sla_days=10, elapsed_hours=240)
    assert early.breach_risk <= mid.breach_risk <= late.breach_risk


def test_historical_lateness_increases_risk():
    on_time = score_sla(sla_days=5, historical_resolution_days=5)
    chronic = score_sla(sla_days=5, historical_resolution_days=15)
    assert chronic.score >= on_time.score
    assert chronic.breach_risk >= on_time.breach_risk


def test_base_priority_floor_is_never_downgraded():
    # A loose SLA would score LOW, but a CRITICAL intake floor must hold.
    assessment = score_sla(sla_days=30, base_priority="CRITICAL")
    assert assessment.priority == Urgency.CRITICAL


def test_determinism_same_inputs_same_output():
    a = score_sla(sla_days=3, elapsed_hours=12, historical_resolution_days=9)
    b = score_sla(sla_days=3, elapsed_hours=12, historical_resolution_days=9)
    assert a == b


def test_breach_risk_is_bounded_unit_interval():
    extreme = score_sla(
        sla_days=1,
        elapsed_hours=10_000,
        historical_resolution_days=100,
        critical_infrastructure=True,
    )
    assert 0.0 <= extreme.breach_risk <= 1.0
    assert 0.0 <= extreme.score <= 1.0
