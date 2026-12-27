"""Citizen sentiment label (English / Hindi / Marathi / Hinglish).

Display-only triage context for officers. It never changes policy, routing,
priority or closure. The intake LLM may supply a label; this lexicon is the
offline fallback and also covers cases filed before the label existed.
"""

from __future__ import annotations

import re

SENTIMENTS: tuple[str, ...] = ("CALM", "CONCERNED", "FRUSTRATED", "DISTRESSED")

_DISTRESSED = re.compile(
    r"\b(?:scared|afraid|terrified|help me|please help|emergency|life in danger|threaten\w*|"
    r"harass\w*|crying|desperate|dying|bachao|darr?)\b"
    r"|डर|बचाओ|जान का खतरा|धमकी|मदद करो|भीती|वाचवा|जीवाला धोका|घाबर",
    re.IGNORECASE,
)
_FRUSTRATED = re.compile(
    r"\b(?:fed up|angry|again and again|no one (?:is )?(?:listen\w*|car\w*|com\w*|respond\w*)|"
    r"nobody (?:is )?(?:listen\w*|car\w*|com\w*|respond\w*)|useless|pathetic|worst|disgusting|"
    r"many times|several times|still not|ignored|how many times|pareshan|koi nahi sun\w*|baar baar)\b"
    r"|परेशान|बार[- ]बार|कोई नहीं सुन|गुस्सा|तंग आ|त्रस्त|वारंवार|कोणी ऐकत नाही|कंटाळ|संताप",
    re.IGNORECASE,
)
_CONCERNED = re.compile(
    r"\b(?:worried|concern\w*|danger\w*|unsafe|risk\w*|urgent\w*|accident\w*|sick|ill|disease|"
    r"children|elderly|hospital|flood\w*|burst|serious|khatra|jaldi)\b"
    r"|चिंता|खतरा|खतरनाक|जल्दी|बीमार|दुर्घटना|धोका|धोकादायक|लवकर|आजारी|अपघात|काळजी",
    re.IGNORECASE,
)


def normalize_sentiment(value: object) -> str | None:
    label = str(value or "").strip().upper()
    return label if label in SENTIMENTS else None


def classify_sentiment(text: str | None) -> str:
    body = text or ""
    if _DISTRESSED.search(body):
        return "DISTRESSED"
    if _FRUSTRATED.search(body):
        return "FRUSTRATED"
    if _CONCERNED.search(body):
        return "CONCERNED"
    return "CALM"


__all__ = ["SENTIMENTS", "classify_sentiment", "normalize_sentiment"]
