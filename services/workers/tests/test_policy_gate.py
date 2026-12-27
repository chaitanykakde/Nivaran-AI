"""Policy gate: locked/sensitive categories can never be auto-closed."""

from __future__ import annotations

import pytest

from policy_gate import LOCKED_AUTO_CLOSE_IDS, evaluate_policy

NORMAL_POLICY = {
    "sensitive": False,
    "identity_hiding": False,
    "auto_resolution_allowed": True,
}


@pytest.mark.parametrize("category_id", sorted(LOCKED_AUTO_CLOSE_IDS))
def test_locked_ids_force_human_review(category_id):
    # Even with permissive row flags, a locked id is pinned to human review.
    decision = evaluate_policy(category_id, NORMAL_POLICY)
    assert decision.requires_human_review is True
    assert decision.auto_close_allowed is False
    assert "locked_category_id" in decision.reasons


def test_normal_category_allows_auto_close():
    decision = evaluate_policy("C002", NORMAL_POLICY)
    assert decision.requires_human_review is False
    assert decision.auto_close_allowed is True
    assert decision.reasons == ()


def test_sensitive_flag_blocks_auto_close_and_forces_masked_relay():
    decision = evaluate_policy("C005", {**NORMAL_POLICY, "sensitive": True})
    assert decision.auto_close_allowed is False
    assert decision.masked_relay_required is True
    assert "sensitive" in decision.reasons


def test_identity_hiding_flag_blocks_auto_close():
    decision = evaluate_policy("C006", {**NORMAL_POLICY, "identity_hiding": True})
    assert decision.auto_close_allowed is False
    assert decision.masked_relay_required is True


def test_auto_resolution_disallowed_blocks_auto_close():
    decision = evaluate_policy("C007", {**NORMAL_POLICY, "auto_resolution_allowed": False})
    assert decision.auto_close_allowed is False
    assert "auto_resolution_disallowed" in decision.reasons


def test_unknown_category_fails_closed():
    decision = evaluate_policy("C999", None)
    assert decision.requires_human_review is True
    assert decision.auto_close_allowed is False
    assert "unknown_category" in decision.reasons
