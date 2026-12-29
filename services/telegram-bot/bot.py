#!/usr/bin/env python3
"""Nivaran Telegram bot.

The talking turn matches the citizen app: speak the welcome, take the next
voice note, convert it to text, send that text to intake, speak the reply,
then wait for the citizen to talk again.

Audio stays in memory only for transcription and is never stored. Secrets stay
in the environment. The current API accepts WEB | APP | WHATSAPP, so this bot
sends channel APP until TELEGRAM is added.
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
PREFS = {}
PROCESSED = set()
DEFAULT_LANG = "hi"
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
        "en": "Namaskar. I am Nivaran. Tell me what happened and where. I will draft the grievance for you to confirm.",
        "hi": "नमस्कार। मैं निवारण हूँ। क्या हुआ और कहाँ, बताएं। मैं शिकायत का मसौदा बनाऊँगा, आप पुष्टि करेंगे।",
        "mr": "नमस्कार. मी निवारण आहे. काय झाले आणि कुठे ते सांगा. मी तक्रारीचा मसुदा तयार करेन, तुम्ही पुष्टी कराल.",
    },
    "speak_now": {
        "en": "Speak now: hold the mic button next to the message box, talk, then release. If you see a camera there, tap it once to get the mic. You can also type.",
        "hi": "अब बोलें: मैसेज बॉक्स के पास माइक बटन दबाकर रखें, बोलें, फिर छोड़ें। वहाँ कैमरा दिखे तो उसे एक बार टैप करें, माइक आ जाएगा। आप लिख भी सकते हैं।",
        "mr": "आता बोला: मेसेज बॉक्सजवळचे माइक बटण दाबून ठेवा, बोला, मग सोडा. तिथे कॅमेरा दिसला तर त्यावर एकदा टॅप करा, माइक येईल. तुम्ही लिहूही शकता.",
    },
    "video_note": {
        "en": "That was a video message, and I can only listen to voice notes. Tap the camera button once to change it to a mic, then hold it and speak.",
        "hi": "यह वीडियो संदेश था, मैं केवल वॉइस नोट सुन सकता हूँ। कैमरा बटन को एक बार टैप करें, माइक आ जाएगा, फिर उसे दबाकर बोलें।",
        "mr": "हा व्हिडिओ संदेश होता, मी फक्त व्हॉइस नोट ऐकू शकतो. कॅमेरा बटणावर एकदा टॅप करा, माइक येईल, मग ते दाबून बोला.",
    },
    "language_set": {
        "en": "I will speak in English.",
        "hi": "मैं हिंदी में बात करूँगा।",
        "mr": "मी मराठीत बोलेन.",
    },
    "share_location": {
        "en": "Share current location",
        "hi": "वर्तमान स्थान भेजें",
        "mr": "सध्याचे स्थान पाठवा",
    },
    "location_received": {
        "en": "Location received.",
        "hi": "स्थान मिल गया।",
        "mr": "स्थान मिळाले.",
    },
    "location_help": {
        "en": "Share the location only if you are at the problem spot. You can also type the place.",
        "hi": "स्थान तभी भेजें जब आप समस्या वाली जगह पर हों। जगह लिख भी सकते हैं।",
        "mr": "समस्येच्या ठिकाणी असाल तरच स्थान पाठवा. ठिकाण लिहूनही सांगू शकता.",
    },
    "use_suggestion": {
        "en": "Use this place",
        "hi": "यही स्थान इस्तेमाल करें",
        "mr": "हेच ठिकाण वापरा",
    },
    "maps_note": {
        "en": "Suggested by Google Maps.",
        "hi": "Google Maps का सुझाव।",
        "mr": "Google Maps ची सूचना.",
    },
    "check_place": {
        "en": "Is this the right place? If not, type or say the correct address or landmark.",
        "hi": "क्या यह सही जगह है? नहीं तो सही पता या पास की पहचान लिखें या बोलें।",
        "mr": "हे ठिकाण बरोबर आहे का? नसेल तर योग्य पत्ता किंवा जवळची खूण लिहा किंवा बोला.",
    },
    "unknown_location": {
        "en": "I don't know the exact location",
        "hi": "सटीक स्थान नहीं पता",
        "mr": "नेमके ठिकाण माहीत नाही",
    },
    "send_photo": {
        "en": "Send a photo of the problem, or skip if you do not have one.",
        "hi": "समस्या की फोटो भेजें, या फोटो न हो तो छोड़ दें।",
        "mr": "समस्येचा फोटो पाठवा, किंवा फोटो नसेल तर वगळा.",
    },
    "skip_photo": {
        "en": "Skip photo",
        "hi": "फोटो छोड़ें",
        "mr": "फोटो वगळा",
    },
    "photo_done": {
        "en": "Photos done",
        "hi": "फोटो पूरे",
        "mr": "फोटो पूर्ण",
    },
    "need_start": {
        "en": "Send /start and tell me the complaint first.",
        "hi": "पहले /start भेजें और शिकायत बताएं।",
        "mr": "आधी /start पाठवा आणि तक्रार सांगा.",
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


def chat_prefs(chat_id):
    prefs = PREFS.get(chat_id)
    if prefs is None:
        # Speak every reply, typed or spoken, the same way the app does.
        prefs = {"language_code": DEFAULT_LANG, "language_locked": False, "voice_mode": True}
        PREFS[chat_id] = prefs
    return prefs


def chat_lang(chat_id, fallback=None):
    prefs = chat_prefs(chat_id)
    lang = (prefs.get("language_code") or "").strip().lower()
    if lang in _LANGS:
        return lang
    if fallback in _LANGS:
        return fallback
    return DEFAULT_LANG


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


def language_keyboard():
    return {
        "inline_keyboard": [[
            {"text": "हिंदी", "callback_data": "lang:hi"},
            {"text": "मराठी", "callback_data": "lang:mr"},
            {"text": "English", "callback_data": "lang:en"},
        ]]
    }


def send_message(chat_id, text, confirm=False, speak=True, markup=None, keyboard=None, speak_lang=None, spoken=None):
    """Show the text at once, then send its voice note. `spoken` replaces the text in the voice note."""
    prefs = chat_prefs(chat_id)
    lang = speak_lang or reply_speech_lang(chat_id, text)
    payload = {
        "chat_id": chat_id,
        "text": text[:4000],
    }
    if markup is not None:
        payload["reply_markup"] = markup
    elif keyboard is not None:
        payload["reply_markup"] = keyboard
        prefs["keyboard_open"] = True
    elif confirm:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": "YES, submit", "callback_data": "confirm_yes"}]]
        }
    elif prefs.get("keyboard_open"):
        payload["reply_markup"] = {"remove_keyboard": True}
    telegram("sendMessage", payload)
    if (payload.get("reply_markup") or {}).get("remove_keyboard"):
        prefs["keyboard_open"] = False
    if speak and prefs.get("voice_mode"):
        # A message holds either its own buttons or the removal of the old location
        # button, so the voice note removes it when the text already has buttons.
        extra = {"clear_keyboard": True} if prefs.get("keyboard_open") and keyboard is None else {}
        send_voice_reply(chat_id, spoken or text, lang, **extra)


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


def reply_speech_lang(chat_id, text, resp=None):
    prefs = chat_prefs(chat_id)
    chosen = chat_lang(chat_id)
    # A language the citizen picked stays in charge, the same way the app speaks
    # the selected language even when a short reply is easy to misread.
    if prefs.get("language_locked") and chosen in _LANGS:
        return chosen
    sess = SESSIONS.get(chat_id) or {}
    api_lang = session_lang(sess, resp, chosen)
    if api_lang in _LANGS:
        return api_lang
    spoken = detect_lang(text)
    return spoken if spoken in _LANGS else chosen


def send_voice_reply(chat_id, text, lang=None, clear_keyboard=False):
    lang = lang or reply_speech_lang(chat_id, text)
    fields = {"chat_id": chat_id}
    if clear_keyboard:
        fields["reply_markup"] = json.dumps({"remove_keyboard": True})
    try:
        try:
            telegram("sendChatAction", {"chat_id": chat_id, "action": "record_voice"})
        except Exception:
            pass
        audio, content_type = b"", ""
        if DEEPGRAM_API_KEY:
            try:
                audio, content_type = synthesize_speech(text, lang)
            except Exception:
                log.exception("direct speech failed, trying the speech api")
        if not audio:
            audio, content_type = api_speech(text, lang)
        if not audio:
            return
        if "ogg" in (content_type or "") or audio[:4] == b"OggS":
            telegram_upload(
                "sendVoice",
                fields,
                {"voice": ("reply.ogg", audio, "audio/ogg")},
            )
        else:
            telegram_upload(
                "sendAudio",
                fields,
                {"audio": ("reply.mp3", audio, content_type or "audio/mpeg")},
            )
        if clear_keyboard:
            chat_prefs(chat_id)["keyboard_open"] = False
    except Exception:
        log.exception("voice reply failed chat_id=%s", chat_id)


def api_speech(text, lang):
    spoken = (text or "").strip()
    if not spoken:
        return b"", ""
    last_error = None
    for base in api_bases():
        try:
            status, audio, content_type = http_bytes(
                "POST",
                base + "/api/speech/tts",
                payload={"text": spoken[:1500], "language": lang},
                headers={"Accept": "audio/mpeg"},
                timeout=40,
            )
        except Exception as exc:
            last_error = exc
            continue
        if status < 400 and audio:
            return audio, (content_type or "audio/mpeg").split(";")[0].strip()
    if last_error:
        raise last_error
    return b"", ""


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


def _sse_event(frame):
    name = None
    data = []
    for line in frame.splitlines():
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if not name or not data:
        return None
    try:
        parsed = json.loads("\n".join(data))
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    return name, parsed


def nivaran_chat(text, lang, message_id, sess=None):
    """Use the same intake stream as the app, then fall back to the finished reply."""
    if sess and sess.get("draft_id") and sess.get("stream_token"):
        body = {
            "draft_id": sess["draft_id"],
            "message_id": message_id,
            "text": text,
        }
        query = urllib.parse.urlencode({"stream_token": sess["stream_token"]})
    else:
        body = {
            "channel": CHANNEL,
            "message_id": message_id,
            "text": text,
            "language_code": lang,
            "transcript_source": "client_stt",
        }
        query = ""
    path = "/api/intake/chat/stream" + (("?" + query) if query else "")
    last_error = None
    for base in api_bases():
        try:
            return _read_chat_stream(base + path, body, lang)
        except RuntimeError:
            raise
        except Exception as exc:
            last_error = exc
            log.warning("intake stream failed base=%s err=%s", base, exc)
    try:
        status, data = nivaran_json(
            "POST",
            "/api/intake/chat" + (("?" + query) if query else ""),
            payload=body,
            timeout=INTAKE_TIMEOUT,
        )
    except Exception as exc:
        raise RuntimeError(str(last_error or exc))
    if status >= 400:
        raise RuntimeError(api_error_text(data, lang))
    return data


def _read_chat_stream(url, body, lang):
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Accept": "text/event-stream",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        response = urllib.request.urlopen(request, timeout=INTAKE_TIMEOUT)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(detail) if detail else {}
        except ValueError:
            parsed = {"detail": ""}
        if exc.code < 500:
            raise RuntimeError(api_error_text(parsed, lang))
        raise
    with response:
        content_type = response.headers.get("Content-Type") or ""
        if response.status < 200 or response.status >= 300 or "text/event-stream" not in content_type:
            raise RuntimeError("Intake streaming is unavailable")
        buffer = ""
        while True:
            piece = response.read(512)
            if not piece:
                break
            buffer += piece.decode("utf-8")
            while True:
                match = re.search(r"\r?\n\r?\n", buffer)
                if not match:
                    break
                frame = buffer[:match.start()]
                buffer = buffer[match.end():]
                event = _sse_event(frame)
                if not event:
                    continue
                name, data = event
                if name == "error":
                    raise RuntimeError(api_error_text(data, lang))
                if name == "done":
                    return data
    raise RuntimeError("The intake stream ended early")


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


def transcribe_via_api(audio_bytes, content_type, language_hint=None):
    if not audio_bytes:
        raise RuntimeError("empty audio")
    query = ""
    if language_hint in _LANGS:
        query = "?" + urllib.parse.urlencode({"language_hint": language_hint})
    last_error = None
    for base in api_bases():
        try:
            status, raw, _ctype = http_bytes(
                "POST",
                base + "/api/speech/stt" + query,
                data=audio_bytes,
                headers={
                    "Accept": "application/json",
                    "Content-Type": content_type or "audio/ogg",
                },
                timeout=40,
            )
        except Exception as exc:
            last_error = exc
            continue
        try:
            payload = json.loads(raw.decode("utf-8") if raw else "{}")
        except ValueError:
            payload = {}
        if status >= 400:
            last_error = RuntimeError(api_error_text(payload, language_hint or DEFAULT_LANG))
            continue
        transcript = clean_transcript(payload.get("transcript") or "")
        language = (payload.get("language") or "").strip().lower()
        if language not in _LANGS:
            language = speech_language(transcript, hint=language_hint)
        return transcript, language
    raise RuntimeError(str(last_error) if last_error else "speech api unavailable")


def transcribe_audio(audio_bytes, content_type, language_hint=None):
    try:
        return transcribe_via_api(audio_bytes, content_type, language_hint)
    except Exception:
        log.exception("speech api transcription failed, trying the local speech key")
    if not DEEPGRAM_API_KEY:
        raise RuntimeError("Speech service is not configured.")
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


def nivaran_authed(method, path, sess, payload=None, timeout=INTAKE_TIMEOUT):
    token = sess.get("stream_token") or ""
    joiner = "&" if "?" in path else "?"
    status, data = nivaran_json(
        method,
        path + joiner + urllib.parse.urlencode({"stream_token": token}),
        payload=payload,
        headers={"Authorization": "Bearer {0}".format(token)},
        timeout=timeout,
    )
    if status >= 400:
        raise RuntimeError(api_error_text(data, sess.get("language_code") or DEFAULT_LANG))
    return data


def nivaran_location(sess, latitude, longitude, accuracy_meters=None):
    payload = {"latitude": latitude, "longitude": longitude}
    if accuracy_meters is not None:
        payload["accuracy_meters"] = accuracy_meters
    return nivaran_authed(
        "POST",
        "/api/intake/session/{0}/location".format(urllib.parse.quote(sess["draft_id"])),
        sess,
        payload=payload,
    )


def nivaran_location_review(sess):
    return nivaran_authed(
        "POST",
        "/api/intake/session/{0}/location-review".format(urllib.parse.quote(sess["draft_id"])),
        sess,
        payload={},
    )


def nivaran_edit(sess, changes):
    return nivaran_authed(
        "PATCH",
        "/api/intake/session/{0}/edit".format(urllib.parse.quote(sess["draft_id"])),
        sess,
        payload=changes,
    )


def nivaran_attachment_action(sess, action):
    return nivaran_authed(
        "POST",
        "/api/intake/session/{0}/attachments/{1}".format(urllib.parse.quote(sess["draft_id"]), action),
        sess,
        payload={},
    )


def nivaran_upload_photo(sess, filename, content, mime_type):
    token = sess.get("stream_token") or ""
    path = "/api/intake/session/{0}/attachments?{1}".format(
        urllib.parse.quote(sess["draft_id"]),
        urllib.parse.urlencode({"stream_token": token}),
    )
    last_error = None
    for base in api_bases():
        boundary = uuid.uuid4().hex
        body = bytearray()
        body.extend("--{0}\r\n".format(boundary).encode("utf-8"))
        body.extend(
            'Content-Disposition: form-data; name="file"; filename="{0}"\r\n'.format(filename).encode("utf-8")
        )
        body.extend("Content-Type: {0}\r\n\r\n".format(mime_type or "image/jpeg").encode("utf-8"))
        body.extend(content)
        body.extend("\r\n--{0}--\r\n".format(boundary).encode("utf-8"))
        request = urllib.request.Request(
            base + path,
            data=bytes(body),
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer {0}".format(token),
                "Content-Type": "multipart/form-data; boundary={0}".format(boundary),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=INTAKE_TIMEOUT) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except ValueError:
                parsed = {"detail": ""}
            if exc.code < 500:
                raise RuntimeError(api_error_text(parsed, sess.get("language_code") or DEFAULT_LANG))
            last_error = RuntimeError(api_error_text(parsed, sess.get("language_code") or DEFAULT_LANG))
        except Exception as exc:
            last_error = exc
    raise RuntimeError(str(last_error) if last_error else "photo upload failed")


def action_types(resp):
    return {
        (action or {}).get("type")
        for action in (resp or {}).get("ui_actions") or []
        if isinstance(action, dict)
    }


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


def remember_session(chat_id, resp, lang):
    sess = SESSIONS.get(chat_id) or {}
    if resp.get("draft_id") and resp.get("draft_id") != sess.get("draft_id"):
        # A new complaint must not inherit the last one's shared pin.
        sess = {}
    sess["draft_id"] = resp.get("draft_id") or sess.get("draft_id")
    if resp.get("stream_token"):
        sess["stream_token"] = resp.get("stream_token")
    sess["language_code"] = lang
    sess["status"] = sess.get("status") or "chatting"
    SESSIONS[chat_id] = sess
    return sess


def prompt_next_turn(chat_id, lang):
    # Explain the mic once per chat. Repeating it after every reply buries the question.
    prefs = chat_prefs(chat_id)
    if prefs.get("mic_hint_shown"):
        return
    prefs["mic_hint_shown"] = True
    send_message(chat_id, t("speak_now", lang), speak=False)


def advance(chat_id, sess, resp):
    lang = reply_speech_lang(chat_id, citizen_reply(resp, chat_lang(chat_id)), resp)
    sess["language_code"] = lang
    chat_prefs(chat_id)["language_code"] = lang if not chat_prefs(chat_id).get("language_locked") else chat_lang(chat_id)
    status = resp.get("status")
    missing = resp.get("missing_required_fields") or []
    text = citizen_reply(resp, lang)
    actions = action_types(resp)
    suggestion = (resp.get("google_address_suggestion") or "").strip()

    if status == "AWAITING_CONFIRM" and not missing:
        sess["status"] = "awaiting_confirm"
        sess.pop("map_suggestion", None)
        send_message(chat_id, text, confirm=True, speak_lang=lang)
        return

    sess["status"] = "chatting"
    card = resp.get("draft_card") or {}
    taluka = (card.get("broad_location_taluka") or "").strip()
    # Location review needs a known taluka, so offer it only then.
    can_review = "REQUEST_LOCATION" in actions and bool(taluka)

    if suggestion:
        # The pin is already shared: ask only whether the place is right.
        # The Google text is shown here and is never kept in the session.
        sess["map_suggestion"] = True
        sess["suggest_taluka"] = taluka
        question = t("check_place", lang)
        rows = [[{"text": t("use_suggestion", lang), "callback_data": "loc_confirm"}]]
        if can_review:
            rows.append([{"text": t("unknown_location", lang), "callback_data": "loc_unknown"}])
        send_message(
            chat_id,
            suggestion + "\n" + t("maps_note", lang) + "\n\n" + question,
            speak_lang=lang,
            spoken=question,
            markup={"inline_keyboard": rows},
        )
        return
    sess.pop("map_suggestion", None)
    sess.pop("suggest_taluka", None)

    if "REQUEST_LOCATION" in actions:
        pinned = bool(sess.get("pin_shared")) or (
            card.get("latitude") is not None and card.get("longitude") is not None
        )
        # Once the pin is shared, only the address or landmark is still needed.
        rows = [] if pinned else [[{"text": t("share_location", lang), "request_location": True}]]
        if can_review:
            rows.append([{"text": t("unknown_location", lang)}])
        send_message(
            chat_id,
            text if pinned else text + "\n\n" + t("location_help", lang),
            speak_lang=lang,
            keyboard={"keyboard": rows, "resize_keyboard": True, "one_time_keyboard": True} if rows else None,
        )
        prompt_next_turn(chat_id, lang)
        return

    if "REQUEST_IMAGES" in actions:
        # The reply already asks for photos, so only the matching button is added.
        if resp.get("attachments"):
            button = {"text": t("photo_done", lang), "callback_data": "photo_done"}
        else:
            button = {"text": t("skip_photo", lang), "callback_data": "photo_skip"}
        send_message(chat_id, text, speak_lang=lang, markup={"inline_keyboard": [[button]]})
        return

    send_message(chat_id, text, speak_lang=lang)
    prompt_next_turn(chat_id, lang)


def begin_voice_chat(chat_id, lang=None):
    prefs = chat_prefs(chat_id)
    prefs["voice_mode"] = True
    prefs["mic_hint_shown"] = False
    if lang in _LANGS:
        prefs["language_code"] = lang
    lang = chat_lang(chat_id)
    send_message(chat_id, t("welcome", lang), markup=language_keyboard())
    # A location button can survive a bot restart, so the next message removes it.
    prefs["keyboard_open"] = True
    prompt_next_turn(chat_id, lang)


def handle_text(chat_id, text, message_id):
    sess = SESSIONS.get(chat_id)
    lang = chat_lang(chat_id, (sess or {}).get("language_code"))

    if text.startswith("/start") or text.startswith("/help"):
        begin_voice_chat(chat_id, lang)
        return

    if text.startswith("/language"):
        send_message(chat_id, t("welcome", lang), speak=False, markup=language_keyboard())
        return

    if sess and text.strip() in MSG["unknown_location"].values():
        handle_callback(chat_id, "loc_unknown", message_id)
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
        if not chat_prefs(chat_id).get("language_locked"):
            lang = detect_lang(text)
            chat_prefs(chat_id)["language_code"] = lang
        resp = nivaran_chat(text, lang, message_id)
        sess = remember_session(chat_id, resp, session_lang(None, resp, lang))
        advance(chat_id, sess, resp)
        return

    try:
        resp = nivaran_chat(text, lang, message_id, sess)
    except Exception:
        log.exception("reply failed, starting a new intake from this message chat_id=%s", chat_id)
        SESSIONS.pop(chat_id, None)
        if not chat_prefs(chat_id).get("language_locked"):
            lang = detect_lang(text)
        resp = nivaran_chat(text, lang, message_id + "-restart")
        sess = remember_session(chat_id, resp, session_lang(None, resp, lang))
        advance(chat_id, sess, resp)
        return
    if resp.get("stream_token"):
        sess["stream_token"] = resp["stream_token"]
    advance(chat_id, sess, resp)


def handle_callback(chat_id, data, update_id):
    sess = SESSIONS.get(chat_id)
    lang = chat_lang(chat_id)
    if data.startswith("lang:"):
        chosen = data.split(":", 1)[1]
        if chosen in _LANGS:
            prefs = chat_prefs(chat_id)
            prefs["language_code"] = chosen
            prefs["language_locked"] = True
            prefs["voice_mode"] = True
            if sess:
                sess["language_code"] = chosen
            send_message(chat_id, t("language_set", chosen), speak_lang=chosen)
            prompt_next_turn(chat_id, chosen)
        return
    if data == "confirm_yes":
        handle_text(chat_id, "yes", "telegram-{0}-cb-{1}".format(chat_id, update_id))
        return
    if not sess or not sess.get("draft_id") or not sess.get("stream_token"):
        send_message(chat_id, t("need_start", lang), speak=False)
        return
    if data == "loc_confirm" and sess.get("map_suggestion"):
        # Send only what the citizen confirmed. The server keeps any landmark they gave.
        changes = {"confirm_suggested_location": True}
        if sess.get("suggest_taluka"):
            changes["broad_location_taluka"] = sess["suggest_taluka"]
        resp = nivaran_edit(sess, changes)
        sess.pop("map_suggestion", None)
        sess.pop("suggest_taluka", None)
        advance(chat_id, sess, resp)
        return
    if data == "loc_unknown":
        advance(chat_id, sess, nivaran_location_review(sess))
        return
    if data == "photo_skip":
        advance(chat_id, sess, nivaran_attachment_action(sess, "skip"))
        return
    if data == "photo_done":
        advance(chat_id, sess, nivaran_attachment_action(sess, "done"))
        return


def handle_location(chat_id, location):
    sess = SESSIONS.get(chat_id)
    lang = chat_lang(chat_id)
    if not sess or not sess.get("draft_id") or not sess.get("stream_token"):
        send_message(chat_id, t("need_start", lang), speak=False)
        return
    accuracy = location.get("horizontal_accuracy")
    resp = nivaran_location(
        sess,
        location.get("latitude"),
        location.get("longitude"),
        accuracy if isinstance(accuracy, (int, float)) else None,
    )
    sess["pin_shared"] = True
    telegram("sendMessage", {
        "chat_id": chat_id,
        "text": t("location_received", lang),
        "reply_markup": {"remove_keyboard": True},
    })
    chat_prefs(chat_id)["keyboard_open"] = False
    advance(chat_id, sess, resp)


def handle_photo(chat_id, message):
    sess = SESSIONS.get(chat_id)
    lang = chat_lang(chat_id)
    if not sess or not sess.get("draft_id") or not sess.get("stream_token"):
        send_message(chat_id, t("need_start", lang), speak=False)
        return
    photos = message.get("photo") or []
    document = message.get("document") or {}
    if photos:
        file_id = photos[-1].get("file_id")
        filename = "photo.jpg"
        mime = "image/jpeg"
    elif str(document.get("mime_type") or "").startswith("image/"):
        file_id = document.get("file_id")
        filename = document.get("file_name") or "photo.jpg"
        mime = document.get("mime_type") or "image/jpeg"
    else:
        send_message(chat_id, t("send_photo", lang), speak=False)
        return
    content = download_telegram_file(file_id)
    resp = nivaran_upload_photo(sess, filename, content, mime)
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
        try:
            handle_callback(chat_id, callback.get("data") or "", update_id)
        except Exception:
            log.exception("callback error chat_id=%s", chat_id)
            send_message(chat_id, t("error", chat_lang(chat_id)), speak=False)
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return
    lang = chat_lang(chat_id)
    text = (message.get("text") or "").strip()
    voice = voice_payload(message)
    message_id = "telegram-{0}-{1}".format(chat_id, message.get("message_id") or update_id)
    try:
        if message.get("location"):
            handle_location(chat_id, message.get("location") or {})
            return
        if message.get("photo") or str((message.get("document") or {}).get("mime_type") or "").startswith("image/"):
            handle_photo(chat_id, message)
            return
        if message.get("video_note"):
            send_message(chat_id, t("video_note", lang), speak=False)
            return
        if not text and voice and voice.get("file_id"):
            prefs = chat_prefs(chat_id)
            prefs["voice_mode"] = True
            audio = download_telegram_file(voice["file_id"])
            hint = lang if prefs.get("language_locked") else None
            text, detected = transcribe_audio(audio, voice.get("mime_type"), hint)
            text = clean_transcript(text)
            # Keep the transcript for the intake turn. The recording itself is discarded.
            log.info("voice transcript chat_id=%s lang=%s text=%s", chat_id, detected, text)
            if not text:
                send_message(chat_id, t("voice_failed", lang), speak_lang=lang)
                prompt_next_turn(chat_id, lang)
                return
            if detected in _LANGS and not prefs.get("language_locked"):
                prefs["language_code"] = detected
                lang = detected
            if chat_id in SESSIONS:
                SESSIONS[chat_id]["language_code"] = lang
        if not text:
            send_message(chat_id, t("text_only", lang), speak_lang=lang)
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
