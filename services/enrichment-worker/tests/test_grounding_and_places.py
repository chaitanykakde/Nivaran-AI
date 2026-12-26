"""Cross-language places, taluka grounding, ownership and misconduct locks (offline)."""

from __future__ import annotations

import pytest

from incident_cluster import places_conflict
from nivaran_catalog.provider import CatalogProvider
from nivaran_catalog.safety_tripwire import alleges_misconduct
from nivaran_catalog.talukas import grounded_taluka
from routing_policy import evaluate


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("वार्ड 4, मेन रोड, हिमायतनगर बस स्टैंड", "Himayatnagar bus stand, Himayatnagar"),
        ("देगलूर बसस्थानक", "Degloor bus stand"),
        ("शिवाजी पुतळा जवळ", "near Shivaji statue"),
        ("शाळेजवळ", "near the school"),
        ("बस स्टँड", "बस स्टैंड के पास"),
    ],
)
def test_same_place_in_two_languages_does_not_conflict(left, right):
    assert not places_conflict(left, right)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("हिमायतनगर बस स्टैंड", "Civil Hospital"),
        ("गणेश मंदिर", "Shivaji statue"),
        ("Ganesh colony", "Vazirabad"),
    ],
)
def test_different_places_still_conflict(left, right):
    assert places_conflict(left, right)


def test_taluka_is_grounded_in_the_citizens_words():
    assert grounded_taluka("Loha", "Mukhed me, bus stand ke piche") == "Mukhed"
    assert grounded_taluka("Mukhed", "Mukhed, Nanded district") == "Mukhed"
    assert grounded_taluka("Loha", "Nanded district, मुखेड बस स्टैंड") == "Mukhed"
    assert grounded_taluka("Degloor", "near Hanegaon village") == "Degloor"


@pytest.mark.parametrize(
    "text",
    ["clerk asked for a bribe", "तलाठी ने रिश्वत मांगी", "कर्मचारी लाच मागत आहे", "rishwat maang raha hai", "corruption in ration office"],
)
def test_misconduct_is_detected(text):
    assert alleges_misconduct(text)


@pytest.mark.parametrize("text", ["water pipe leaking", "लाचार लोग पानी के लिए परेशान", "road broken near bridge"])
def test_ordinary_complaints_are_not_misconduct(text):
    assert not alleges_misconduct(text)


def test_misconduct_never_goes_to_the_accused_department():
    decision = evaluate(CatalogProvider(), category_id="C013", department_id="D006", misconduct=True)
    assert (decision.lane, decision.department_id) == ("HUMAN_QUEUE", "D020")
    assert decision.identity_hiding and decision.reason_code == "MISCONDUCT_ALLEGATION"


def test_protected_secondary_issue_protects_the_case():
    decision = evaluate(
        CatalogProvider(), category_id="C001", department_id="D001", is_compound=True, secondary_category_ids=["C017"]
    )
    assert decision.identity_hiding and decision.lane == "HUMAN_QUEUE"
