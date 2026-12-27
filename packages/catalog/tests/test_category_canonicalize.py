"""Tank-overflow paraphrases must share canonical category C003."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api"))

from nivaran_catalog.category_canonicalize import canonical_category_id
from domain.classify import classify


TANK_BURST = [
    "Overhead water tank overflow flooding Nanded ward 12 lane since dawn, tank valve stuck open",
    "Nanded ward 12 residents report the overhead drinking-water tank valve jammed open and the lane is flooded since morning",
    "Stuck-open overhead tank valve flooding the lane beside Nanded ward 12 municipal tank since early morning",
    "Overhead water tank overflow flooding Nanded ward 12 lane again after repair, valve still leaking",
    "नांदेड वार्ड 12 में सुबह से ओवरहेड पानी की टंकी का वाल्व खुला रह गया है और गली में पानी भर गया है",
    "नांदेड वॉर्ड १२ मध्ये पहाटेपासून ओव्हरहेड पाण्याच्या टाकीचा व्हॉल्व्ह उघडा राहिला असून गल्लीत पाणी साचले आहे",
]


def test_tank_paraphrases_canonicalize_to_c003():
    for text in TANK_BURST:
        assert canonical_category_id(text, "C027") == "C003"
        assert canonical_category_id(text, "C003") == "C003"
        policy = classify(text)
        assert policy is not None
        assert policy.category_id == "C003"


def test_tanker_delay_stays_c004():
    text = "Municipal water tanker arrived late in Nanded ward 12 this morning, residents queued for drinking water"
    policy = classify(text)
    assert policy is not None
    assert policy.category_id == "C004"
    assert canonical_category_id(text, "C004") == "C004"


def test_streetlight_not_remapped():
    text = "Street lights not working in Nanded ward 12 near the municipal tank since last night"
    policy = classify(text)
    assert policy is not None
    assert policy.category_id == "C009"
    assert canonical_category_id(text, "C009") == "C009"
