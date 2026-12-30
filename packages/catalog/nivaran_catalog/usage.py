"""Structured, best-effort provider telemetry. Never accept prompt or response text."""
from contextlib import contextmanager
from contextvars import ContextVar
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
import json
import os
import re
import threading
from time import monotonic
from uuid import UUID, uuid4

STAGES = frozenset(("INTAKE", "EMBEDDING", "STT", "TTS", "POLICY_SHIELD", "AGENT_1_PLANNER",
                    "PHOTO_PRECHECK", "AGENT_2_JUDGE", "SLA_WATCHDOG", "NOTICE_COLLECTOR"))
PROVIDERS = frozenset(("deepseek", "gemini", "deepgram", "sarvam", "deterministic", "other"))
STATUSES = frozenset(("SUCCESS", "ERROR", "TIMEOUT", "RATE_LIMITED_429", "FALLBACK", "SHORT_CIRCUIT"))
_context = ContextVar("usage_context", default={})
_attempt = ContextVar("usage_attempt", default=None)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="usage-db")
_pending = threading.BoundedSemaphore(256)


@contextmanager
def usage_context(**values):
    token = _context.set({**_context.get(), **values})
    try:
        yield
    finally:
        _context.reset(token)


def cost(stage, provider, rates, prompt=None, cached=None, completion=None, seconds=None, cache_hit=False):
    if provider == "deterministic" or stage == "EMBEDDING" and cache_hit:
        return Decimal(0)
    if not rates:
        return None
    if stage == "STT":
        return Decimal(str(seconds)) * Decimal(str(rates["audio_minute"])) / 60 if seconds is not None else None
    if prompt is None:
        return None
    input_rate = Decimal(str(rates["input"]))
    if stage == "EMBEDDING":
        return prompt * input_rate / 1_000_000
    if completion is None:
        return None
    cached = min(cached or 0, prompt)
    return ((prompt - cached) * input_rate + cached * Decimal(str(rates.get("cached", input_rate)))
            + completion * Decimal(str(rates["output"]))) / 1_000_000


def count(*values):
    return next((n for n in values if type(n) is int and 0 <= n <= 2_147_483_647), None)


def provider_counts(payload):
    usage = payload.get("usage") or payload.get("usageMetadata") or {}
    details = usage.get("prompt_tokens_details") or {}
    output = count(usage.get("completion_tokens"), usage.get("total_output_tokens"), usage.get("output_tokens"), usage.get("candidatesTokenCount"))
    if output is not None and "candidatesTokenCount" in usage:
        output += count(usage.get("thoughtsTokenCount"), 0)
    return dict(prompt=count(usage.get("prompt_tokens"), usage.get("total_input_tokens"), usage.get("input_tokens"), usage.get("promptTokenCount")),
                cached=count(usage.get("prompt_cache_hit_tokens"), details.get("cached_tokens"),
                             usage.get("cachedContentTokenCount"), usage.get("total_cached_tokens"), (usage.get("input_tokens_details") or {}).get("cached_tokens")),
                completion=output)


def error_status(exc):
    code = getattr(getattr(exc, "response", None), "status_code", None) or getattr(exc, "status_code", None)
    if code == 429:
        return "RATE_LIMITED_429"
    if code in (408, 504) or "timeout" in type(exc).__name__.lower():
        return "TIMEOUT"
    return "ERROR"


def _persist(values):
    try:
        from nivaran_db.conn import connect

        with connect(connect_timeout=2) as db:
            db.execute("""INSERT INTO ai_usage_events
                (event_key,run_id,grievance_id,incident_id,policy_version,stage,provider,model_id,prompt_tokens,
                 cached_tokens,completion_tokens,audio_seconds,cost_usd,cost_inr,latency_ms,cache_hit,status,
                 langfuse_trace_url,recovered_429)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (event_key) DO NOTHING""", values)
    except Exception:
        # A telemetry outage must never affect the service or log citizen inputs.
        pass
    finally:
        _pending.release()


def _match(value, pattern):
    return value if isinstance(value, str) and re.fullmatch(pattern, value) else None


def _uuid(value):
    return UUID(str(value)) if value else None


def record_usage_event(stage, provider, model, started, *, prompt=None, cached=None, completion=None,
                       seconds=None, cache_hit=False, status="SUCCESS", recovered_429=False,
                       event_key=None, run_id=None, usd=None):
    if not (os.getenv("DATABASE_URL") and os.getenv("NIVARAN_USAGE_TELEMETRY", "1") == "1"):
        return
    if stage not in STAGES or provider not in PROVIDERS or status not in STATUSES:
        return
    context = _context.get()
    try:
        model = ("DETERMINISTIC_CODE" if provider == "deterministic" else
                 _match(model, r"(?:deepseek|gemini|nova|flux|whisper|saarika|saaras|sarvam|openai/|google/|deepseek-ai/)[A-Za-z0-9_./:-]{0,119}")
                 or "UNKNOWN_MODEL")
        if provider == "deterministic":
            prompt = cached = completion = 0
        else:
            prompt, cached, completion = map(count, (prompt, cached, completion))
        seconds = Decimal(str(seconds)) if seconds is not None else None
        if seconds is not None and (not seconds.is_finite() or not 0 <= seconds < 100_000_000):
            seconds = None
        try:
            price = json.loads(os.getenv("NIVARAN_USAGE_PRICING_JSON", "{}")).get(f"{provider}/{model}")
            usd = usd if usd is not None else cost(stage, provider, price, prompt, cached, completion, seconds, cache_hit)
            if usd is not None and (not usd.is_finite() or usd < 0):
                usd = None
        except (ValueError, TypeError, AttributeError, KeyError, InvalidOperation):
            usd = None
        try:
            fx = Decimal(os.getenv("USD_TO_INR", "0"))
            inr = usd * fx if usd is not None and fx.is_finite() and fx > 0 else None
        except InvalidOperation:
            inr = None
        if usd == 0:
            inr = Decimal(0)
        values = (event_key or uuid4(), _uuid(run_id or context.get("run_id")),
                  _match(context.get("grievance_id"), r"GRV-\d{4}-\d{1,12}"),
                  _match(context.get("incident_id"), r"INC-\d{4}-[D\d]{1,12}|[a-f0-9-]{36}"),
                  _match(context.get("policy_version"), r"V\d{1,6}"),
                  stage, provider, model, prompt, cached, completion, seconds, usd, inr,
                  max(0, int((monotonic() - started) * 1000)), cache_hit, status,
                  _match(context.get("trace_url"), r"https://(?:us\.|eu\.)?cloud\.langfuse\.com/project/[a-zA-Z0-9]+/traces/[a-f0-9]{32}"),
                  recovered_429)
    except (ValueError, TypeError, ArithmeticError):
        return
    if _pending.acquire(blocking=False):
        try:
            _executor.submit(_persist, values)
        except RuntimeError:
            _pending.release()


def timed_stage(stage):
    from functools import wraps

    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = monotonic()
            try:
                result = function(*args, **kwargs)
            except Exception:
                record_usage_event(stage, "deterministic", "", started, status="ERROR")
                raise
            record_usage_event(stage, "deterministic", "", started)
            return result
        return wrapped
    return decorate


def provider_attempt_failed(exc):
    attempt = _attempt.get()
    if attempt is not None:
        attempt["status"] = error_status(exc)
        attempt["had_429"] |= attempt["status"] == "RATE_LIMITED_429"


def observe_provider(stage, provider, model, call, *, fallback=False, recovered_429=False, run_id=None,
                     count_prompt=None):
    """Observe one actual HTTP response. Its payload remains with the caller.

    ``count_prompt`` supplies input tokens when a successful response reports none.
    """
    started = monotonic()
    attempt = {"status": None, "had_429": False}
    token = _attempt.set(attempt)
    try:
        response = call()
    except Exception as exc:
        record_usage_event(stage, provider, model, started, status=attempt["status"] or error_status(exc), run_id=run_id)
        raise
    finally:
        _attempt.reset(token)
    try:
        payload = response.json()
        status = ("RATE_LIMITED_429" if response.status_code == 429 else
                  "TIMEOUT" if response.status_code in (408, 504) else
                  "ERROR" if response.status_code >= 400 else "FALLBACK" if fallback else "SUCCESS")
        metadata = payload.get("metadata") or {}
        counts = provider_counts(payload)
        if counts["prompt"] is None and count_prompt and response.status_code < 400:
            counting = monotonic()
            try:
                counts["prompt"] = count(count_prompt())
            except Exception:
                pass  # The call stays visibly unpriced.
            started += monotonic() - counting
        record_usage_event(stage, provider, model if stage == "STT" else
                           payload.get("model") or payload.get("modelVersion") or model,
                           started, status=status, seconds=metadata.get("duration") if stage == "STT" else None,
                           recovered_429=(recovered_429 or attempt["had_429"]) and response.status_code < 400,
                           run_id=run_id, **counts)
    except (ValueError, TypeError, AttributeError):
        record_usage_event(stage, provider, model, started, status="ERROR", run_id=run_id)
    return response
