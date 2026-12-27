"""Model-selected explanations safe for anonymous publication."""
SENTENCES = {
    "intake": (
        "The report needs more information before it can be filed.",
        "The location needs clarification so the correct department can respond.",
        "The citizen can provide an optional photo before reviewing the draft.",
        "The intake details are ready for the citizen to review and confirm.",
    ),
    "planner": (
        "The reported problem requires physical work by an eligible department.",
        "More than one department is required to complete the reported work.",
        "The departments need to complete their assigned work in dependency order.",
        "The available information is insufficient for safe automated dispatch.",
        "An authorized informational correction is available for verification.",
        "The department must submit evidence before the incident can be considered for closure.",
    ),
    "judge": (
        "The submitted evidence supports every required checklist item.",
        "The submission does not establish that all required work was completed.",
        "The photo does not show the repair clearly enough for verification.",
        "The completion note does not establish that the required work was completed.",
    ),
}


def approved_explanation(stage: str, value: object) -> list[str]:
    if not isinstance(value,list):
        return []
    allowed = SENTENCES[stage]
    return list(dict.fromkeys(item for item in value if isinstance(item,str) and item in allowed))[:3]


def explanation_prompt(stage: str) -> str:
    import json

    return (" Include public_explanation as an array of up to three applicable sentences copied exactly "
            "from this list. Choose distinct sentences that explain the decision and evidence. "
            "Never include case text, identities or locations. " + json.dumps(SENTENCES[stage]))
