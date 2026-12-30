"""Notice contracts share the supplied policy vocabulary without granting action authority."""

import pytest
from nivaran_contracts.notices import NoticeSummary
from nivaran_contracts.policy import PolicyCodeSet
from pydantic import ValidationError


@pytest.mark.parametrize(
    "version,category,department",
    [
        ("V1", "C030", "D020"),
        ("V2", "C040", "D028"),
        ("V3", "C050", "D028"),
        ("V4", "C060", "D028"),
    ],
)
def test_notice_ids_follow_exact_server_owned_policy_context(
    version, category, department
):
    result = NoticeSummary.model_validate(
        {
            "title": "Synthetic notice",
            "is_citizen_relevant": True,
            "confidence": 0.9,
            "category_ids": [category],
            "department_ids": [department],
        },
        context={"policy_codes": PolicyCodeSet.for_version(version)},
    )
    assert result.category_ids == [category] and result.department_ids == [department]


@pytest.mark.parametrize(
    "category,department", [("C061", "D028"), ("C060", "D029"), ("C000", "D001")]
)
def test_notice_rejects_unknown_supplied_codes(category, department):
    with pytest.raises(ValidationError):
        NoticeSummary(
            title="Synthetic",
            is_citizen_relevant=True,
            confidence=0.9,
            category_ids=[category],
            department_ids=[department],
        )


def test_notice_cannot_accept_v4_category_under_v2_context():
    with pytest.raises(ValidationError):
        NoticeSummary.model_validate(
            {
                "title": "Synthetic",
                "is_citizen_relevant": True,
                "confidence": 0.9,
                "category_ids": ["C060"],
            },
            context={"policy_codes": PolicyCodeSet.for_version("V2")},
        )
