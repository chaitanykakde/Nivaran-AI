"""Server-side Deepgram STT/TTS proxy.

The browser records audio and this module forwards it to Deepgram. Audio is held
only in memory for the request and is never written to disk, S3, or the database.
The Deepgram API key stays on the server.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from time import monotonic

from nivaran_contracts.i18n import detect_lang, normalize_lang

LISTEN_URL = "https://api.deepgram.com/v1/listen"
LIVE_LISTEN_URL = "wss://api.deepgram.com/v1/listen"
SPEAK_URL = "https://api.deepgram.com/v2/speak"
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TTS_CHARS = 1500
STT_TIMEOUT = 25.0
TTS_TIMEOUT = 25.0

# Indian-accent Flux voices. Marathi Flux is Early Access but live on this key.
TTS_VOICES = {
    "en": "flux-priya-en",
    "hi": "flux-anjali-hi",
    "mr": "flux-sneha-mr",
}

_AUDIO_TYPES = {
    "audio/webm",
    "audio/webm;codecs=opus",
    "audio/ogg",
    "audio/ogg;codecs=opus",
    "audio/mp4",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "application/octet-stream",
}


class SpeechError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _repo_env_key() -> str:
    """Local-dev fallback: read gitignored repo .env when the process env is empty."""
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.is_file():
        return ""
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if not line or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "DEEPGRAM_API_KEY":
                return value.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def api_key() -> str:
    if os.environ.get("DEEPGRAM_ENABLED") == "0":
        return ""
    return (os.environ.get("DEEPGRAM_API_KEY") or "").strip() or _repo_env_key()


def speech_available() -> bool:
    return bool(api_key())


def normalize_audio_type(content_type: str | None) -> str:
    raw = (content_type or "").split(";")[0].strip().lower()
    full = (content_type or "").strip().lower()
    if full in _AUDIO_TYPES or raw in _AUDIO_TYPES or raw.startswith("audio/"):
        return content_type.strip() if content_type else "audio/webm"
    return "audio/webm"


def resolve_language(transcript: str, deepgram_langs: list[str] | None, hint: str | None = None) -> str:
    detected = None
    for code in deepgram_langs or []:
        base = normalize_lang(code)
        # normalize_lang maps unknown codes to English; keep only explicit hits.
        raw = (code or "").strip().lower().replace("_", "-").split("-", 1)[0]
        if raw in ("en", "hi", "mr"):
            detected = base
            break
    # A transliterated place name can make the provider tag an otherwise English
    # sentence as Hindi. Require multiple distinct English grammar words.
    english_anchors = set(re.findall(r"\b(?:the|is|are|has|have|was|at|from|with|near|for|in)\b", transcript.lower()))
    devanagari_words = re.findall(r"[\u0900-\u097f]+", transcript)
    if deepgram_langs is not None and len(english_anchors) >= 3 and len(devanagari_words) <= 1:
        return "en"
    return detect_lang(transcript, detected or hint)


def _headers() -> dict[str, str]:
    key = api_key()
    if not key:
        raise SpeechError("Speech service is not configured.", 503)
    return {"Authorization": f"Token {key}"}


def _provider_languages(alternative: dict[str, Any]) -> list[str]:
    """Use the dominant supported per-word language when Deepgram tags a mixed turn."""
    codes = (
        str(word.get("language") or "").lower().split("-", 1)[0]
        for word in alternative.get("words") or ()
    )
    counts = Counter(code for code in codes if code in {"en", "hi", "mr"})
    ordered = [code for code, _ in counts.most_common()]
    return ordered or alternative.get("languages") or []


def _keyterms() -> list[str]:
    """Local place names, so "Bhokar" is not heard as an English word."""
    from nivaran_catalog.talukas import TALUKA_DEVANAGARI_ALIASES, TALUKA_NAMES

    native_names = {alias for aliases in TALUKA_DEVANAGARI_ALIASES.values() for alias in aliases}
    return sorted({*TALUKA_NAMES, *native_names, "Kamgar Chowk", "Shivaji Chowk", "कामगार चौक", "शिवाजी चौक"})


def _normalize_transcribed_taluka(text: str) -> str:
    # Observed Nova-3 rendering of Mudkhed immediately before an explicit taluka label.
    return re.sub(r"(?<![\w\u0900-\u097f])मुधखेडित(?=\s+तालुका(?![\w\u0900-\u097f]))", "मुदखेड", text)


def _listen_params(language_hint: str | None = None) -> list[tuple[str, str]]:
    # ``multi`` follows the speaker between Marathi, Hindi and English.
    params = [("model", "nova-3"), ("language", "multi"), ("smart_format", "true")]
    hint = (language_hint or "").strip().lower().replace("_", "-").split("-", 1)[0]
    hints = (hint,) if hint in ("en", "hi", "mr") else ("en", "hi", "mr")
    return params + [("language_hint", code) for code in hints] + [("keyterm", term) for term in _keyterms()]


def live_listen_url(language_hint: str | None = None, *, container_audio: bool = False) -> str:
    """Deepgram streaming URL. PCM stays in memory and is never stored."""
    params = _listen_params(language_hint) + [
        ("interim_results", "true"),
        ("endpointing", "450"),
    ]
    if not container_audio:
        params.extend([("encoding", "linear16"), ("sample_rate", "16000"), ("channels", "1")])
    return f"{LIVE_LISTEN_URL}?{urlencode(params)}"


def parse_live_event(raw: str | bytes | dict[str, Any], language_hint: str | None = None) -> dict[str, Any] | None:
    """Map a Deepgram live payload to a small client event. Audio is never included."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    if isinstance(raw, str):
        import json

        try:
            payload = json.loads(raw)
        except ValueError:
            return None
    else:
        payload = raw
    if not isinstance(payload, dict):
        return None
    kind = payload.get("type")
    if kind == "UtteranceEnd":
        return {"type": "utterance_end"}
    if kind == "SpeechStarted":
        return {"type": "speech_started"}
    if kind != "Results":
        return None
    try:
        alt = payload["channel"]["alternatives"][0]
    except (KeyError, IndexError, TypeError):
        return None
    transcript = _normalize_transcribed_taluka((alt.get("transcript") or "").strip())
    langs = _provider_languages(alt)
    language = resolve_language(transcript, langs, language_hint) if transcript else None
    return {
        "type": "transcript",
        "transcript": transcript,
        "is_final": bool(payload.get("is_final")),
        "speech_final": bool(payload.get("speech_final")),
        "language": language,
    }


def transcribe(audio: bytes, content_type: str | None = None, language_hint: str | None = None) -> dict[str, Any]:
    if not audio:
        raise SpeechError("No audio was received.", 400)
    if len(audio) > MAX_AUDIO_BYTES:
        raise SpeechError("Recording is too long. Please speak a shorter message.", 413)

    import httpx
    from nivaran_catalog.usage import observe_provider

    mime = normalize_audio_type(content_type)
    params = _listen_params(language_hint)
    meter = "nova-3:multi:recorded" + (":keyterm" if any(key == "keyterm" for key, _ in params) else "")
    try:
        resp = observe_provider("STT", "deepgram", meter, lambda: httpx.post(
            LISTEN_URL,
            params=params,
            content=audio,
            headers={**_headers(), "Content-Type": mime},
            timeout=STT_TIMEOUT,
        ))
    except httpx.HTTPError as exc:
        raise SpeechError("Could not reach the speech service. Please try again.", 502) from exc

    if resp.status_code >= 400:
        raise SpeechError("Could not transcribe that recording. Please try again.", 502)

    try:
        payload = resp.json()
        channel = payload["results"]["channels"][0]
        alt = channel["alternatives"][0]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise SpeechError("Speech service returned an unexpected response.", 502) from exc

    transcript = _normalize_transcribed_taluka((alt.get("transcript") or "").strip())
    if not transcript:
        raise SpeechError("Could not understand the recording. Please speak again.", 422)

    langs = _provider_languages(alt)
    if not langs and channel.get("detected_language"):
        langs = [channel["detected_language"]]
    language = resolve_language(transcript, langs, language_hint)
    confidence = alt.get("confidence")
    return {
        "transcript": transcript,
        "language": language,
        "confidence": confidence,
    }


def synthesize(text: str, language: str | None = None) -> tuple[bytes, str]:
    cleaned = (text or "").strip()
    if not cleaned:
        raise SpeechError("Nothing to speak.", 400)
    if len(cleaned) > MAX_TTS_CHARS:
        cleaned = cleaned[:MAX_TTS_CHARS]

    lang = resolve_language(cleaned, None, language)
    model = TTS_VOICES.get(lang, TTS_VOICES["en"])

    import httpx
    from nivaran_catalog.usage import error_status, record_usage_event
    from domain.usage_pricing import speech_cost

    started = monotonic()
    try:
        resp = httpx.post(
            SPEAK_URL,
            params={"model": model},
            json={"text": cleaned},
            headers={**_headers(), "Content-Type": "application/json"},
            timeout=TTS_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        record_usage_event("TTS", "deepgram", model, started, status=error_status(exc))
        raise SpeechError("Could not reach the speech service. Please try again.", 502) from exc

    spoken = resp.status_code < 400 and bool(resp.content)
    record_usage_event("TTS", "deepgram", model, started, usd=speech_cost(model, cleaned) if spoken else None,
                       status="SUCCESS" if spoken else "RATE_LIMITED_429" if resp.status_code == 429 else "ERROR")
    if not spoken:
        raise SpeechError("Could not generate speech. Please try again.", 502)

    ctype = resp.headers.get("Content-Type") or "audio/mpeg"
    return resp.content, ctype.split(";")[0].strip()
