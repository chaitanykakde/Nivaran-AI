"""Nivaran WhatsApp bot — text-only webhook that drives the Nivaran intake API.

Separate service from the ticket API. Meta delivers WhatsApp text to POST /webhook;
the bot detects language, runs start -> reply -> confirm per phone-number session,
and replies on WhatsApp (Graph API) with the next question or the #GRV number.

Secrets come from env (never code/logs): WHATSAPP_VERIFY_TOKEN, WHATSAPP_TOKEN,
WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_APP_SECRET. The Nivaran API is reached at
NIVARAN_API_BASE (internal http://api:8000 on the compose network).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import uuid

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("whatsapp-bot")

VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
WA_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
NIVARAN_API = os.environ.get("NIVARAN_API_BASE", "http://api:8000").rstrip("/")
GRAPH = os.environ.get("WHATSAPP_GRAPH_BASE", "https://graph.facebook.com/v21.0")

app = FastAPI(title="Nivaran WhatsApp Bot")

# --- in-memory session store (one active session per phone; v1) --------------
SESSIONS: dict[str, dict] = {}
PROCESSED: dict[str, None] = {}  # bounded set of handled WhatsApp message_ids

_GRV_RE = re.compile(r"GRV-\d{4}-\d{6}", re.IGNORECASE)
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_MARATHI_HINT = re.compile(r"(आहे|नाही|मला|तुम्ही|कुठे|पाहिजे|तक्रार|रस्ता|पाणी)")
_CONFIRM = {"yes", "y", "confirm", "ok", "okay", "haan", "haa", "correct",
            "हाँ", "हां", "हा", "हो", "होय", "ठीक", "बरोबर", "सही"}

# Localized bot-authored strings (the API already returns its questions localized).
MSG = {
    "text_only": {
        "en": "This service accepts text messages only. Please type your complaint in a few words.",
        "hi": "यह सेवा केवल टेक्स्ट संदेश स्वीकार करती है। कृपया अपनी शिकायत कुछ शब्दों में लिखें।",
        "mr": "ही सेवा फक्त मजकूर संदेश स्वीकारते. कृपया तुमची तक्रार काही शब्दांत लिहा.",
    },
    "confirm_prompt": {
        "en": "Please review and reply 'yes' to submit your complaint, or add more details.",
        "hi": "कृपया जाँचें और जमा करने के लिए 'हाँ' लिखें, या और जानकारी जोड़ें।",
        "mr": "कृपया तपासा आणि सबमिट करण्यासाठी 'हो' लिहा, किंवा अधिक माहिती द्या.",
    },
    "submitted": {
        "en": "Your complaint is registered. Reference: {grv}. Save this to check status later.",
        "hi": "आपकी शिकायत दर्ज हो गई है। संदर्भ: {grv}. स्थिति देखने के लिए इसे सहेजें।",
        "mr": "तुमची तक्रार नोंदवली आहे. संदर्भ: {grv}. स्थिती पाहण्यासाठी हे जतन करा.",
    },
    "status": {
        "en": "Complaint {grv}: status is {status}.",
        "hi": "शिकायत {grv}: स्थिति {status} है।",
        "mr": "तक्रार {grv}: स्थिती {status} आहे.",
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
}


def t(key: str, lang: str, **kw) -> str:
    return MSG[key].get(lang, MSG[key]["en"]).format(**kw)


def detect_lang(text: str) -> str:
    if _DEVANAGARI.search(text):
        return "mr" if _MARATHI_HINT.search(text) else "hi"
    return "en"


# --- Nivaran intake API client ----------------------------------------------
def _client() -> httpx.Client:
    return httpx.Client(timeout=30.0)


def nivaran_start(text: str, lang: str, message_id: str) -> dict:
    with _client() as c:
        r = c.post(f"{NIVARAN_API}/api/intake/session/start", json={
            "channel": "WHATSAPP", "message_id": message_id, "text": text,
            "language_code": lang, "transcript_source": "client_stt",
        })
        r.raise_for_status()
        return r.json()


def nivaran_reply(draft_id: str, token: str, text: str, message_id: str) -> dict:
    with _client() as c:
        r = c.post(f"{NIVARAN_API}/api/intake/session/{draft_id}/reply",
                   params={"stream_token": token},
                   headers={"Authorization": f"Bearer {token}"},
                   json={"message_id": message_id, "text": text})
        r.raise_for_status()
        return r.json()


def nivaran_confirm(draft_id: str, token: str) -> dict:
    with _client() as c:
        r = c.post(f"{NIVARAN_API}/api/intake/session/{draft_id}/confirm",
                   params={"stream_token": token},
                   headers={"Authorization": f"Bearer {token}"})
        r.raise_for_status()
        return r.json()


def nivaran_status(grv: str) -> dict | None:
    with _client() as c:
        r = c.get(f"{NIVARAN_API}/api/grievances/{grv}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()


# --- WhatsApp Graph API sender ----------------------------------------------
def send_whatsapp(to: str, body: str) -> None:
    if not (WA_TOKEN and PHONE_NUMBER_ID):
        log.warning("WhatsApp send skipped: WHATSAPP_TOKEN/PHONE_NUMBER_ID not set (to=%s)", to)
        return
    with _client() as c:
        resp = c.post(
            f"{GRAPH}/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {WA_TOKEN}", "Content-Type": "application/json"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text",
                  "text": {"body": body}},
        )
        if resp.status_code >= 400:
            log.error("WhatsApp send failed %s: %s", resp.status_code, resp.text[:300])


# --- webhook verification (GET) ---------------------------------------------
@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY_TOKEN and VERIFY_TOKEN:
        return PlainTextResponse(p.get("hub.challenge", ""), status_code=200)
    return PlainTextResponse("forbidden", status_code=403)


@app.get("/health")
def health():
    return {"status": "ok", "service": "whatsapp-bot"}


def _valid_signature(raw: bytes, header: str | None) -> bool:
    if not APP_SECRET:
        return True  # not configured yet (dev); allow so Meta setup can proceed
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


# --- incoming messages (POST) -----------------------------------------------
@app.post("/webhook")
async def receive(request: Request):
    raw = await request.body()
    if not _valid_signature(raw, request.headers.get("X-Hub-Signature-256")):
        return PlainTextResponse("bad signature", status_code=403)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"ok": True}, status_code=200)

    # Acknowledge fast; process inline (fast path). Meta retries on non-200.
    try:
        _handle(data)
    except Exception:  # never fail the 200 ack
        log.exception("handler error")
    return JSONResponse({"ok": True}, status_code=200)


def _handle(data: dict) -> None:
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            if "messages" not in value:  # status-only (delivered/read) -> ignore
                continue
            for msg in value["messages"]:
                _handle_message(msg)


def _handle_message(msg: dict) -> None:
    mid = msg.get("id")
    phone = msg.get("from")
    if not mid or not phone or mid in PROCESSED:
        return
    PROCESSED[mid] = None
    if len(PROCESSED) > 5000:  # bound memory
        for k in list(PROCESSED)[:1000]:
            PROCESSED.pop(k, None)

    sess = SESSIONS.get(phone)
    lang = (sess or {}).get("language_code", "en")

    if msg.get("type") != "text":
        send_whatsapp(phone, t("text_only", lang))
        return

    text = (msg.get("text", {}).get("body") or "").strip()
    if not text:
        return

    # A bare #GRV number -> status lookup (works any time).
    m = _GRV_RE.search(text)
    if m and (not sess or sess.get("status") == "submitted" or len(text) <= 20):
        grv = m.group(0).upper()
        st = nivaran_status(grv)
        send_whatsapp(phone, t("status", lang, grv=grv, status=st["status"]) if st
                      else t("not_found", lang, grv=grv))
        return

    try:
        if sess is None or sess.get("status") in (None, "submitted"):
            lang = detect_lang(text)
            resp = nivaran_start(text, lang, mid)
            sess = {"phone": phone, "draft_id": resp["draft_id"],
                    "stream_token": resp.get("stream_token"), "language_code": lang,
                    "status": "chatting"}
            SESSIONS[phone] = sess
        else:
            draft_id, token = sess["draft_id"], sess["stream_token"]
            # Confirm step.
            if sess.get("status") == "awaiting_confirm" and text.lower() in _CONFIRM:
                commit = nivaran_confirm(draft_id, token)
                sess["status"] = "submitted"
                sess["grievance_id"] = commit["grievance_id"]
                sess["receipt_token"] = commit.get("receipt_token")  # kept in memory only
                send_whatsapp(phone, t("submitted", lang, grv=commit["grievance_id"]))
                return
            resp = nivaran_reply(draft_id, token, text, mid)

        # Advance based on API state.
        _advance(phone, sess, resp)
    except httpx.HTTPError:
        log.exception("nivaran api error")
        send_whatsapp(phone, t("error", lang))


def _advance(phone: str, sess: dict, resp: dict) -> None:
    lang = sess["language_code"]
    status = resp.get("status")
    questions = resp.get("questions") or []
    missing = resp.get("missing_required_fields") or []

    if status == "AWAITING_CONFIRM" and not missing:
        sess["status"] = "awaiting_confirm"
        card = resp.get("draft_card") or {}
        summary = card.get("scrubbed_summary") or ""
        label = card.get("category_label") or ""
        line = f"{label} — {summary}".strip(" —")
        send_whatsapp(phone, (line + "\n\n" if line else "") + t("confirm_prompt", lang))
    elif questions:
        sess["status"] = "chatting"
        send_whatsapp(phone, "\n".join(questions))
    else:
        # NEEDS_INFO with no explicit question text — nudge for more detail.
        sess["status"] = "chatting"
        send_whatsapp(phone, t("confirm_prompt", lang) if status == "AWAITING_CONFIRM"
                      else t("text_only", lang))


__all__ = ["app"]
