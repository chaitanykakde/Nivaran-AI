"""Unit tests for the shared taluka text scanner (English + Devanagari)."""

from __future__ import annotations

import pytest

from nivaran_catalog.talukas import TALUKA_NAMES, scan_taluka


@pytest.mark.parametrize(
    "text,expected",
    [
        ("water pipe leaking in Mukhed", "Mukhed"),
        ("problem near NANDED bus stand", "Nanded"),       # case-insensitive
        ("मुखेड मध्ये पाईप गळती आहे", "Mukhed"),            # Marathi spelling
        ("नांदेड येथे रस्त्यावर खड्डे", "Nanded"),           # Marathi spelling
        ("streetlight not working near Lohara", None),      # word-boundary: not Loha
        ("no water supply here", None),                     # no taluka named
        ("", None),
        (None, None),
    ],
)
def test_scan_taluka_english_and_devanagari(text, expected):
    assert scan_taluka(text) == expected


def test_every_taluka_name_is_scannable():
    for name in TALUKA_NAMES:
        assert scan_taluka(f"issue reported in {name} area") == name


def test_allowed_list_constrains_and_returns_catalog_spelling():
    # Devanagari resolves to canonical, then is returned only if in the closed list.
    assert scan_taluka("मुखेड", allowed=["Mukhed", "Nanded"]) == "Mukhed"
    assert scan_taluka("Loha colony", allowed=["Mukhed", "Nanded"]) is None
