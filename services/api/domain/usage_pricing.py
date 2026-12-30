"""List-price reporting over append-only usage counters."""

from decimal import Decimal, InvalidOperation
import json
import os


DEPLOY = "https://deploy.com/pricing"
GEMINI = "https://developers.googleblog.com/gemini-embedding-available-gemini-api/"
DEEPGRAM = "https://deepgram.com/pricing"
FX_SOURCE = "https://www.federalreserve.gov/releases/h10/hist/dat00_in.htm"
FX_DATE = "2026-12-24"
# Federal Reserve H.10 December 28 release, latest available observation in that release.
REFERENCE_FX = Decimal("92.84")
LIST_RATES = {
    "deepseek/deepseek-ai/deepseek-v4.1-flash-1214": {
        "input": ".10", "cached": ".003", "output": ".35", "source": DEPLOY,
    },
    "gemini/gemini-embedding-001": {"input": ".15", "source": GEMINI},
    "deepgram/nova-3:multi:recorded": {"audio_minute": ".0052", "source": DEEPGRAM},
    "deepgram/nova-3:multi:recorded:keyterm": {"audio_minute": ".0065", "source": DEEPGRAM},
    "deepgram/nova-3:multi:live:keyterm": {"audio_minute": ".0071", "source": DEEPGRAM},
    "deepgram/nova-3:multi:live": {"audio_minute": ".0058", "source": DEEPGRAM},
    # Spoken replies are billed per 1,000 input characters and priced when recorded.
    **{f"deepgram/{voice}": {"kilo_characters": ".045", "source": DEEPGRAM}
       for voice in ("flux-priya-en", "flux-anjali-hi", "flux-sneha-mr")},
}


def speech_cost(model, text):
    rate = LIST_RATES.get(f"deepgram/{model}", {}).get("kilo_characters")
    return len(text) * Decimal(rate) / 1000 if rate else None


def pricing():
    rates = LIST_RATES.copy()
    try:
        overrides = json.loads(os.getenv("NIVARAN_USAGE_PRICING_JSON", "{}"))
        for key, entry in overrides.items():
            if not isinstance(entry, dict):
                continue
            fields = {field: Decimal(str(entry[field])) for field in
                      ("input", "cached", "output", "audio_minute") if field in entry}
            if fields and all(value.is_finite() and value >= 0 for value in fields.values()):
                rates[key] = {field: str(value) for field, value in fields.items()}
    except (ValueError, TypeError, AttributeError, InvalidOperation):
        pass
    try:
        configured = Decimal(os.getenv("USD_TO_INR", "0"))
        if configured.is_finite() and configured > 0:
            return rates, configured, {"usd_inr": configured, "fx_basis": "Configured rate"}
    except InvalidOperation:
        pass
    return rates, REFERENCE_FX, {
        "usd_inr": REFERENCE_FX, "fx_basis": "Federal Reserve H.10", "fx_date": FX_DATE, "fx_source": FX_SOURCE,
    }


# Rates are bound JSON parameters; only known meter/model pairs can acquire a price.
# Existing recorded amounts win. Legacy voice rows carry no live/recorded discriminator.
PRICED = """
    SELECT e.*, effective.usd AS reported_usd,
        coalesce(e.cost_inr, effective.usd * %s) AS reported_inr,
        CASE WHEN e.provider='deterministic' OR (e.stage='EMBEDDING' AND e.cache_hit)
                THEN 'NO_PROVIDER_CHARGE'
             WHEN e.cost_usd IS NOT NULL THEN 'RECORDED_ESTIMATE'
             WHEN effective.usd IS NOT NULL THEN 'LIST_RATE_ESTIMATE'
             ELSE 'UNAVAILABLE' END AS pricing_basis,
        rate.value->>'source' AS pricing_source
    FROM ai_usage_events e
    CROSS JOIN LATERAL (SELECT %s::jsonb -> (e.provider || '/' ||
        CASE WHEN e.provider='gemini' THEN regexp_replace(e.model_id,'^models/','') ELSE e.model_id END
    ) AS value) rate
    CROSS JOIN LATERAL (SELECT coalesce(e.cost_usd, CASE
        WHEN e.provider='deterministic' OR (e.stage='EMBEDDING' AND e.cache_hit) THEN 0
        WHEN e.stage='STT' THEN e.audio_seconds * (rate.value->>'audio_minute')::numeric / 60
        WHEN e.stage='EMBEDDING' THEN e.prompt_tokens * (rate.value->>'input')::numeric / 1000000
        WHEN e.prompt_tokens IS NOT NULL AND e.completion_tokens IS NOT NULL THEN (
            (e.prompt_tokens - least(coalesce(e.cached_tokens,0),e.prompt_tokens)) * (rate.value->>'input')::numeric
            + least(coalesce(e.cached_tokens,0),e.prompt_tokens) *
              coalesce((rate.value->>'cached')::numeric,(rate.value->>'input')::numeric)
            + e.completion_tokens * (rate.value->>'output')::numeric
        ) / 1000000 END) AS usd) effective
"""
