#!/usr/bin/env python3
"""Nivaran Telegram bot.

Citizens can type or send a voice note. Voice is converted to text with
Deepgram, then the same intake flow runs: start -> reply -> confirm -> status.

The current API accepts WEB | APP | WHATSAPP, so this bot sends channel APP
until TELEGRAM is added. Secrets stay in the environment, never in code.
The live API is served through CloudFront; /api/* is proxied to the backend.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("telegram-bot")

ROOT = Path(__file__).resolve().parent
SESSIONS = {}
PROCESSED = set()
VOICE_MODE = set()
# Same Deepgram voices as the live website / backend speech proxy.
TTS_MODELS = {
    "en": "flux-priya-en",
    "hi": "flux-anjali-hi",
    "mr": "flux-sneha-mr",
}

_GRV_RE = re.compile(r"GRV-\d{4}-\d{6}", re.IGNORECASE)
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_MARATHI_HINT = re.compile(r"(आहे|नाही|मला|तुम्ही|कुठे|पाहिजे|तक्रार|रस्ता|पाणी)")
_CONFIRM = {
    "yes", "y", "confirm", "ok", "okay", "haan", "haa", "correct", "submit",
    "हाँ", "हां", "हा", "हो", "होय", "ठीक", "बरोबर", "सही", "पुष्टि", "पुष्टी",
}
_LANGS = {"en", "hi", "mr"}
DEFAULT_API = "https://dq8boqvd8dkmu.cloudfront.net"
DEFAULT_API_FALLBACK = "http://13.201.215.140:8000"
INTAKE_TIMEOUT = 60
STT_KEYTERMS = [
    "Nanded",
    "Nanded railway station",
    "नांदेड",
    "नांदेड रेल्वे स्टेशन",
    "नांदेड रेलवे स्टेशन",
    "pothole",
    "खड्डा",
    "गड्ढा",
    "street light",
    "water supply",
    "Ardhapur",
    "Bhokar",
    "Biloli",
    "Degloor",
    "Dharmabad",
    "Hadgaon",
    "Himayatnagar",
    "Kandhar",
    "Kinwat",
    "Loha",
    "Mahur",
    "Mudkhed",
    "Mukhed",
    "Naigaon",
    "Umri",
]
_STT_FIXES = (
    (re.compile(r"\bnan[\s-]*dead\b", re.IGNORECASE), "Nanded"),
    (re.compile(r"\bnandid\b", re.IGNORECASE), "Nanded"),
    (re.compile(r"\bnamdev\b", re.IGNORECASE), "Nanded"),
    (re.compile(r"नामदेव"), "नांदेड"),
    (re.compile(r"\bporthole\b", re.IGNORECASE), "pothole"),
    (re.compile(r"गद्दा"), "गड्ढा"),
)

MSG = {
    "welcome": {
        "en": "Namaskar. I am Nivaran. Type your complaint, or send a voice note, including what happened and where. You can also send a GRV number to check status.",
        "hi": "नमस्कार। मैं निवारण हूँ। अपनी शिकायत लिखें या वॉइस नोट भेजें, क्या हुआ और कहाँ हुआ। स्थिति देखने के लिए GRV नंबर भी भेज सकते हैं।",
        "mr": "नमस्कार. मी निवारण आहे. तुमची तक्रार लिहा किंवा व्हॉइस नोट पाठवा, काय झाले आणि कुठे झाले. स्थिती पाहण्यासाठी GRV क्रमांकही पाठवू शकता.",
    },
    "text_only": {
        "en": "Please type your complaint, or send a voice note.",
        "hi": "कृपया अपनी शिकायत लिखें, या वॉइस नोट भेजें।",
        "mr": "कृपया तुमची तक्रार लिहा, किंवा व्हॉइस नोट पाठवा.",
    },
    "listening": {
        "en": "Listening to your voice note...",
        "hi": "आपका वॉइस नोट सुन रहा हूँ...",
        "mr": "तुमची व्हॉइस नोट ऐकत आहे...",
    },
    "heard": {
        "en": "I heard: {text}",
        "hi": "मैंने सुना: {text}",
        "mr": "मी ऐकले: {text}",
    },
    "voice_failed": {
        "en": "I could not understand that voice note. Please try again, or type your complaint.",
        "hi": "वह वॉइस नोट समझ नहीं आया। फिर से भेजें, या शिकायत लिख दें।",
        "mr": "ती व्हॉइस नोट समजली नाही. पुन्हा पाठवा, किंवा तक्रार लिहा.",
    },
    "confirm_prompt": {
        "en": "Please review and reply YES to submit your complaint, or add more details.",
        "hi": "कृपया जाँचें और जमा करने के लिए हाँ लिखें, या और जानकारी जोड़ें।",
        "mr": "कृपया तपासा आणि सबमिट करण्यासाठी हो लिहा, किंवा अधिक माहिती द्या.",
    },
    "submitted": {
        "en": "Your complaint is registered. Reference: {grv}. Save this to check status later.",
        "hi": "आपकी शिकायत दर्ज हो गई है। संदर्भ: {grv}. स्थिति देखने के लिए इसे सहेजें।",
        "mr": "तुमची तक्रार नोंदवली आहे. संदर्भ: {grv}. स्थिती पाहण्यासाठी हे जतन करा.",
    },
    "status": {
        "en": "Complaint {grv}: {status}.",
        "hi": "शिकायत {grv}: {status}।",
        "mr": "तक्रार {grv}: {status}.",
    },
    "not_found": {
        "en": "No complaint found for {grv}. Please check the reference number.",
        "hi": "{grv} के लिए कोई शिकायत नहीं मिली। कृपया संदर्भ संख्या जाँचें।",
        "mr": "{grv} साठी तक्रार सापडली नाही. कृपया संदर्भ क्रमांक तपासा.",
    },
    "error": {
        "en": "Something went wrong. Please try again in a moment.",
        "hi": "कुछ गलत हुआ। कृपया थोड़ी देर में पुनः प्रयास करें।",
        "mr": "काहीतरी चूक झाली. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
    },
    "need_more": {
        "en": "Please share a little more detail, including the place and what happened.",
        "hi": "कृपया स्थान और क्या हुआ, इसकी थोड़ी और जानकारी दें।",
        "mr": "कृपया ठिकाण आणि काय झाले याची थोडी अधिक माहिती द्या.",
    },
}


def load_env_file(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


load_env_file(ROOT / ".env")
load_env_file(ROOT.parent.parent / ".env")

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
DEEPGRAM_API_KEY = os.environ.get("DEEPGRAM_API_KEY", "").strip()
NIVARAN_API = os.environ.get("NIVARAN_API_BASE", DEFAULT_API).rstrip("/")
NIVARAN_API_FALLBACK = os.environ.get("NIVARAN_API_FALLBACK", DEFAULT_API_FALLBACK).rstrip("/")
CHANNEL = os.environ.get("NIVARAN_CHANNEL", "APP").strip() or "APP"
TELEGRAM_API = "https://api.telegram.org/bot{0}".format(BOT_TOKEN)


def t(key, lang, **kwargs):
    table = MSG[key]
    text = table.get(lang) or table["en"]
    return text.format(**kwargs)


def detect_lang(text):
    if _DEVANAGARI.search(text or ""):
        return "mr" if _MARATHI_HINT.search(text) else "hi"
    return "en"


def session_lang(sess, resp=None, fallback="en"):
    api_lang = ((resp or {}).get("detected_language") or "").strip().lower()
    if api_lang in _LANGS:
        return api_lang
    card_lang = (((resp or {}).get("draft_card") or {}).get("detected_language") or "").strip().lower()
    if card_lang in _LANGS:
        return card_lang
    sess_lang = ((sess or {}).get("language_code") or "").strip().lower()
    if sess_lang in _LANGS:
        return sess_lang
    return fallback if fallback in _LANGS else "en"


def api_error_text(data, lang):
    if isinstance(data, dict):
        if data.get("error") == "junk_limited":
            return data.get("detail") or t("need_more", lang)
        detail = data.get("detail")
        if isinstance(detail, str) and detail.strip():
            cleaned = detail.strip()
            lowered = cleaned.lower()
            if "<html" in lowered or "<!doctype" in lowered or len(cleaned) > 240:
                return t("error", lang)
            return cleaned
    return t("error", lang)


def citizen_reply(resp, lang):
    resp = resp or {}
    message = (resp.get("citizen_message") or "").strip()
    if message:
        return message
    questions = [q.strip() for q in (resp.get("questions") or []) if str(q).strip()]
    if questions:
        return "\n".join(questions)
    if resp.get("status") == "AWAITING_CONFIRM":
        return draft_summary(resp.get("draft_card"), lang)
    return t("need_more", lang)


def format_status(data, lang):
    data = data or {}
    status = (data.get("status") or "UNKNOWN").replace("_", " ")
    parts = [t("status", lang, grv=data.get("grievance_id") or "", status=status)]
    label = (data.get("category_label") or "").strip()
    taluka = (data.get("broad_location_taluka") or "").strip()
    summary = (data.get("scrubbed_summary") or "").strip()
    if label:
        parts.append(label)
    if taluka:
        parts.append(taluka)
    if summary:
        parts.append(summary)
    return "\n".join(parts)


def http_json(method, url, payload=None, headers=None, timeout=30):
    data = None
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body) if body else {}
        except ValueError:
            parsed = {"detail": ""}
        return exc.code, parsed


def telegram(method, payload=None, timeout=35):
    status, data = http_json(
        "POST",
        "{0}/{1}".format(TELEGRAM_API, method),
        payload=payload or {},
        timeout=timeout,
    )
    if status >= 400 or not data.get("ok"):
        raise RuntimeError("Telegram {0} failed: {1}".format(method, data))
    return data.get("result")


def send_message(chat_id, text, confirm=False, speak=True):
    payload = {
        "chat_id": chat_id,
        "text": text[:4000],
    }
    if confirm:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": "YES, submit", "callback_data": "confirm_yes"}]]
        }
    telegram("sendMessage", payload)
    if speak and chat_id in VOICE_MODE:
        send_voice_reply(chat_id, text)


def tts_model(lang):
    return TTS_MODELS.get(lang) or TTS_MODELS["en"]


def http_bytes(method, url, payload=None, data=None, headers=None, timeout=40):
    req_headers = dict(headers or {})
    body = data
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type") or ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Content-Type") or ""


def synthesize_speech(text, lang):
    if not DEEPGRAM_API_KEY:
        raise RuntimeError("DEEPGRAM_API_KEY is missing")
    spoken = (text or "").strip()
    if not spoken:
        return b"", ""
    # Same website voices, but ogg/opus so Telegram can play a voice note.
    query = urllib.parse.urlencode({
        "model": tts_model(lang),
        "encoding": "opus",
        "container": "ogg",
    })
    status, audio, content_type = http_bytes(
        "POST",
        "https://api.deepgram.com/v2/speak?" + query,
        payload={"text": spoken[:1500]},
        headers={
            "Authorization": "Token {0}".format(DEEPGRAM_API_KEY),
            "Accept": "audio/ogg",
        },
        timeout=40,
    )
    if status >= 400 or not audio:
        raise RuntimeError("speech tts failed: {0}".format(status))
    return audio, (content_type or "audio/ogg").split(";")[0].strip()


def telegram_upload(method, fields, files):
    boundary = uuid.uuid4().hex
    body = bytearray()
    for name, value in fields.items():
        body.extend("--{0}\r\n".format(boundary).encode("utf-8"))
        body.extend('Content-Disposition: form-data; name="{0}"\r\n\r\n'.format(name).encode("utf-8"))
        body.extend(str(value).encode("utf-8"))
        body.extend(b"\r\n")
    for name, (filename, content, content_type) in files.items():
        body.extend("--{0}\r\n".format(boundary).encode("utf-8"))
        body.extend(
            'Content-Disposition: form-data; name="{0}"; filename="{1}"\r\n'.format(name, filename).encode("utf-8")
        )
        body.extend("Content-Type: {0}\r\n\r\n".format(content_type).encode("utf-8"))
        body.extend(content)
        body.extend(b"\r\n")
    body.extend("--{0}--\r\n".format(boundary).encode("utf-8"))
    request = urllib.request.Request(
        "{0}/{1}".format(TELEGRAM_API, method),
        data=bytes(body),
        headers={"Content-Type": "multipart/form-data; boundary={0}".format(boundary)},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok"):
        raise RuntimeError("Telegram {0} failed: {1}".format(method, payload))
    return payload.get("result")


def send_voice_reply(chat_id, text):
    lang = (SESSIONS.get(chat_id) or {}).get("language_code") or detect_lang(text)
    try:
        audio, content_type = synthesize_speech(text, lang)
        if not audio:
            return
        telegram_upload(
            "sendVoice",
            {"chat_id": chat_id},
            {"voice": ("reply.ogg", audio, "audio/ogg")},
        )
    except Exception:
        log.exception("voice reply failed chat_id=%s", chat_id)


def api_bases():
    bases = []
    for base in (NIVARAN_API, NIVARAN_API_FALLBACK):
        cleaned = (base or "").rstrip("/")
        if cleaned and cleaned not in bases:
            bases.append(cleaned)
    return bases


def nivaran_json(method, path, payload=None, headers=None, timeout=INTAKE_TIMEOUT):
    last_status = 0
    last_data = {}
    last_error = None
    for attempt in range(2):
        for base in api_bases():
            try:
                status, data = http_json(
                    method,
                    base + path,
                    payload=payload,
                    headers=headers,
                    timeout=timeout,
                )
            except Exception as exc:
                last_error = exc
                log.warning("intake call failed base=%s path=%s err=%s", base, path, exc)
                continue
            if status < 500:
                return status, data
            last_status, last_data = status, data
            log.warning("intake call %s %s -> %s", base, path, status)
        if attempt == 0:
            time.sleep(0.5)
    if last_status:
        return last_status, last_data
    raise RuntimeError(str(last_error) if last_error else "intake api unavailable")


def nivaran_start(text, lang, message_id):
    status, data = nivaran_json(
        "POST",
        "/api/intake/session/start",
        payload={
            "channel": CHANNEL,
            "message_id": message_id,
            "text": text,
            "language_code": lang,
            "transcript_source": "client_stt",
        },
        timeout=INTAKE_TIMEOUT,
    )
    if status >= 400:
        raise RuntimeError(api_error_text(data, lang))
    return data


def nivaran_reply(draft_id, token, text, message_id):
    status, data = nivaran_json(
        "POST",
        "/api/intake/session/{0}/reply?{1}".format(
            urllib.parse.quote(draft_id),
            urllib.parse.urlencode({"stream_token": token}),
        ),
        payload={"message_id": message_id, "text": text},
        headers={"Authorization": "Bearer {0}".format(token)},
        timeout=INTAKE_TIMEOUT,
    )
    if status >= 400:
        raise RuntimeError(api_error_text(data, "en"))
    return data


def nivaran_confirm(draft_id, token):
    status, data = nivaran_json(
        "POST",
        "/api/intake/session/{0}/confirm?{1}".format(
            urllib.parse.quote(draft_id),
            urllib.parse.urlencode({"stream_token": token}),
        ),
        headers={"Authorization": "Bearer {0}".format(token)},
        timeout=INTAKE_TIMEOUT,
    )
    if status >= 400:
        raise RuntimeError(api_error_text(data, "en"))
    return data


def download_telegram_file(file_id):
    info = telegram("getFile", {"file_id": file_id})
    file_path = (info or {}).get("file_path")
    if not file_path:
        raise RuntimeError("Telegram file path missing")
    url = "https://api.telegram.org/file/bot{0}/{1}".format(BOT_TOKEN, file_path)
    request = urllib.request.Request(url)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def speech_language(transcript, deepgram_langs=None, hint=None):
    # Latin transcripts are English even if Deepgram guesses Hindi.
    if transcript and not _DEVANAGARI.search(transcript):
        return "en"
    guessed = detect_lang(transcript)
    if guessed in _LANGS:
        return guessed
    for code in deepgram_langs or []:
        raw = (code or "").strip().lower().replace("_", "-").split("-", 1)[0]
        if raw in _LANGS:
            return raw
    if hint in _LANGS:
        return hint
    return "en"


def clean_transcript(text):
    cleaned = (text or "").strip()
    for pattern, replacement in _STT_FIXES:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned.strip()


def _listen_once(audio_bytes, content_type, language):
    query_items = [
        ("model", "nova-3"),
        ("language", language),
        ("smart_format", "true"),
    ]
    query_items.extend(("keyterm", term) for term in STT_KEYTERMS)
    query = urllib.parse.urlencode(query_items)
    status, raw, _ctype = http_bytes(
        "POST",
        "https://api.deepgram.com/v1/listen?" + query,
        data=audio_bytes,
        headers={
            "Authorization": "Token {0}".format(DEEPGRAM_API_KEY),
            "Content-Type": content_type or "audio/ogg",
        },
        timeout=40,
    )
    try:
        payload = json.loads(raw.decode("utf-8") if raw else "{}")
    except ValueError:
        payload = {}
    if status >= 400:
        raise RuntimeError("speech stt failed: {0}".format(status))
    channels = (((payload.get("results") or {}).get("channels")) or [])
    if not channels:
        return "", []
    alternatives = (channels[0] or {}).get("alternatives") or []
    if not alternatives:
        return "", []
    alt = alternatives[0] or {}
    transcript = clean_transcript(alt.get("transcript") or "")
    langs = list(alt.get("languages") or [])
    detected = (channels[0] or {}).get("detected_language")
    if detected:
        langs.append(detected)
    return transcript, langs


def transcript_score(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    score = min(len(cleaned), 80)
    lowered = cleaned.lower()
    for term in STT_KEYTERMS:
        if term.lower() in lowered or term in cleaned:
            score += 25
    if _MARATHI_HINT.search(cleaned):
        score += 8
    return score


def transcribe_audio(audio_bytes, content_type):
    if not DEEPGRAM_API_KEY:
        raise RuntimeError("DEEPGRAM_API_KEY is missing")
    if not audio_bytes:
        raise RuntimeError("empty audio")
    # Website STT is nova-3 + language=multi. For Hindi/Marathi voice notes,
    # also try hi/mr so place names like नांदेड are less likely to drop.
    transcript, langs = _listen_once(audio_bytes, content_type, "multi")
    best_text, best_langs = transcript, langs
    if _DEVANAGARI.search(transcript or ""):
        for language in ("hi", "mr"):
            try:
                candidate, candidate_langs = _listen_once(audio_bytes, content_type, language)
            except Exception:
                log.exception("secondary stt failed language=%s", language)
                continue
            if transcript_score(candidate) > transcript_score(best_text):
                best_text, best_langs = candidate, candidate_langs
    return best_text, speech_language(best_text, best_langs)


def voice_payload(message):
    voice = message.get("voice") or message.get("audio")
    if not voice:
        return None
    return {
        "file_id": voice.get("file_id"),
        "mime_type": voice.get("mime_type") or "audio/ogg",
    }


def nivaran_status(grv):
    status, data = nivaran_json("GET", "/api/grievances/{0}".format(urllib.parse.quote(grv)), timeout=30)
    if status == 404:
        return None
    if status >= 400:
        raise RuntimeError("status failed: {0}".format(data))
    return data


def draft_summary(card, lang):
    card = card or {}
    lines = []
    label = (card.get("category_label") or "").strip()
    summary = (card.get("scrubbed_summary") or "").strip()
    taluka = (card.get("broad_location_taluka") or "").strip()
    locality = (card.get("broad_location_locality") or "").strip()
    place = " · ".join([part for part in [taluka, locality] if part])
    if label:
        lines.append(label)
    if place:
        lines.append(place)
    if summary:
        lines.append(summary)
    body = "\n".join(lines).strip()
    prompt = t("confirm_prompt", lang)
    return (body + "\n\n" + prompt) if body else prompt


def advance(chat_id, sess, resp):
    lang = session_lang(sess, resp)
    sess["language_code"] = lang
    status = resp.get("status")
    missing = resp.get("missing_required_fields") or []
    text = citizen_reply(resp, lang)

    if status == "AWAITING_CONFIRM" and not missing:
        sess["status"] = "awaiting_confirm"
        send_message(chat_id, text, confirm=True)
        return

    sess["status"] = "chatting"
    send_message(chat_id, text)


def handle_text(chat_id, text, message_id):
    sess = SESSIONS.get(chat_id)
    lang = (sess or {}).get("language_code") or detect_lang(text)

    if text.startswith("/start") or text.startswith("/help"):
        send_message(chat_id, t("welcome", lang if sess else "en"))
        return

    match = _GRV_RE.search(text)
    if match and (not sess or sess.get("status") == "submitted" or len(text) <= 24 or text.startswith("/status")):
        grv = match.group(0).upper()
        status = nivaran_status(grv)
        send_message(
            chat_id,
            format_status(status, lang) if status else t("not_found", lang, grv=grv),
        )
        return

    if sess and sess.get("status") == "awaiting_confirm" and text.strip().lower() in _CONFIRM:
        commit = nivaran_confirm(sess["draft_id"], sess["stream_token"])
        sess["status"] = "submitted"
        sess["grievance_id"] = commit.get("grievance_id")
        sess["receipt_token"] = commit.get("receipt_token")
        lang = session_lang(sess, commit, lang)
        submitted = t("submitted", lang, grv=commit["grievance_id"])
        extra = (commit.get("citizen_message") or "").strip()
        send_message(chat_id, submitted if not extra else submitted + "\n\n" + extra)
        return

    if sess is None or sess.get("status") in (None, "submitted"):
        lang = detect_lang(text)
        resp = nivaran_start(text, lang, message_id)
        sess = {
            "draft_id": resp["draft_id"],
            "stream_token": resp.get("stream_token"),
            "language_code": session_lang(None, resp, lang),
            "status": "chatting",
        }
        SESSIONS[chat_id] = sess
        advance(chat_id, sess, resp)
        return

    try:
        resp = nivaran_reply(sess["draft_id"], sess["stream_token"], text, message_id)
    except Exception:
        log.exception("reply failed, starting a new intake from this message chat_id=%s", chat_id)
        SESSIONS.pop(chat_id, None)
        lang = detect_lang(text)
        resp = nivaran_start(text, lang, message_id + "-restart")
        sess = {
            "draft_id": resp["draft_id"],
            "stream_token": resp.get("stream_token"),
            "language_code": session_lang(None, resp, lang),
            "status": "chatting",
        }
        SESSIONS[chat_id] = sess
        advance(chat_id, sess, resp)
        return
    if resp.get("stream_token"):
        sess["stream_token"] = resp["stream_token"]
    advance(chat_id, sess, resp)


def handle_update(update):
    update_id = update.get("update_id")
    if update_id in PROCESSED:
        return
    PROCESSED.add(update_id)
    if len(PROCESSED) > 5000:
        for old in list(PROCESSED)[:1000]:
            PROCESSED.discard(old)

    callback = update.get("callback_query")
    if callback:
        chat = ((callback.get("message") or {}).get("chat") or {})
        chat_id = chat.get("id")
        telegram("answerCallbackQuery", {"callback_query_id": callback.get("id")})
        if chat_id is None:
            return
        if callback.get("data") == "confirm_yes":
            handle_text(chat_id, "yes", "telegram-{0}-cb-{1}".format(chat_id, update_id))
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return
    lang = (SESSIONS.get(chat_id) or {}).get("language_code") or "en"
    text = (message.get("text") or "").strip()
    voice = voice_payload(message)
    message_id = "telegram-{0}-{1}".format(chat_id, message.get("message_id") or update_id)
    try:
        if not text and voice and voice.get("file_id"):
            VOICE_MODE.add(chat_id)
            audio = download_telegram_file(voice["file_id"])
            text, detected = transcribe_audio(audio, voice.get("mime_type"))
            text = clean_transcript(text)
            log.info("voice transcript chat_id=%s lang=%s text=%s", chat_id, detected, text)
            if not text:
                send_message(chat_id, t("voice_failed", lang), speak=False)
                return
            lang = detected
            if chat_id in SESSIONS:
                SESSIONS[chat_id]["language_code"] = detected
        if not text:
            send_message(chat_id, t("text_only", lang))
            return
        handle_text(chat_id, text, message_id)
    except Exception as exc:
        log.exception("handler error chat_id=%s", chat_id)
        detail = str(exc).strip()
        looks_html = "<html" in detail.lower() or "<!doctype" in detail.lower()
        if detail and not looks_html and not detail.lower().startswith("telegram") and len(detail) < 240:
            send_message(chat_id, detail, speak=False)
            return
        send_message(chat_id, t("voice_failed" if voice else "error", lang), speak=False)


def run():
    if not BOT_TOKEN:
        log.error("TELEGRAM_BOT_TOKEN is missing")
        return 1
    me = telegram("getMe")
    telegram("deleteWebhook", {"drop_pending_updates": False})
    log.info("Nivaran Telegram bot polling as @%s", me.get("username"))
    offset = 0
    while True:
        try:
            updates = telegram(
                "getUpdates",
                {"timeout": 25, "offset": offset, "allowed_updates": ["message", "callback_query"]},
                timeout=35,
            ) or []
            for update in updates:
                offset = max(offset, int(update.get("update_id", 0)) + 1)
                handle_update(update)
        except KeyboardInterrupt:
            log.info("stopped")
            return 0
        except Exception:
            log.exception("poll error")
            time.sleep(3)


if __name__ == "__main__":
    sys.exit(run())
