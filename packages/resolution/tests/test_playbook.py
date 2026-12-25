"""Playbook is DATA: every category maps, locked five are human-only."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_resolution.playbook import (
    ACTION_TYPES,
    CLOSE_CITIZEN_CONFIRMATION,
    CLOSE_HUMAN_ONLY,
    LOCKED_CATEGORY_IDS,
    PLAYBOOK,
    get_resolution_playbook,
    is_ai_closeable,
)

LOCKED = {"C010", "C017", "C018", "C026", "C030"}


def test_every_category_c001_to_c030_is_mapped():
    expected = {f"C{n:03d}" for n in range(1, 31)}
    assert set(PLAYBOOK) == expected


def test_action_types_are_from_the_closed_set():
    for entry in PLAYBOOK.values():
        assert entry.action_type in ACTION_TYPES


def test_locked_five_are_human_only_and_not_ai_closeable():
    assert LOCKED_CATEGORY_IDS == LOCKED
    for cid in LOCKED:
        entry = PLAYBOOK[cid]
        assert entry.close_rule == CLOSE_HUMAN_ONLY
        assert entry.ai_closeable is False
        assert is_ai_closeable(cid) is False


def test_non_locked_use_citizen_confirmation_and_are_ai_closeable():
    for cid, entry in PLAYBOOK.items():
        if cid in LOCKED:
            continue
        assert entry.close_rule == CLOSE_CITIZEN_CONFIRMATION
        assert entry.ai_closeable is True


def test_department_and_sla_match_catalog_values():
    # Spot-check against grievance_category_master.csv.
    assert PLAYBOOK["C001"].department_id == "D001"
    assert PLAYBOOK["C001"].default_sla_days == 5
    assert PLAYBOOK["C017"].department_id == "D017"
    assert PLAYBOOK["C030"].default_sla_days == 3


def test_get_resolution_playbook_unknown_is_none():
    assert get_resolution_playbook("C999") is None
    assert get_resolution_playbook(None) is None


def test_catalog_override_forces_human_only_for_sensitive():
    class _Policy:
        sensitive = True
        identity_hiding = False
        auto_resolution_allowed = False
        department_id = "D004"
        sla_days = 9

    class _Catalog:
        def category(self, cid):
            return _Policy()

    entry = get_resolution_playbook("C011", catalog=_Catalog())
    assert entry.department_id == "D004"
    assert entry.default_sla_days == 9
    assert entry.ai_closeable is False  # catalog says sensitive -> human only
