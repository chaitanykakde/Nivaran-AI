#!/usr/bin/env python3
"""Nivaran email agent.

Reads complaints sent to one intake address, passes them to the same intake API
as the app and the Telegram bot, and replies in the same email thread with
whatever is still missing. A complaint is submitted only after the citizen
replies YES to the summary.

The mailbox may also hold personal mail. Only messages addressed to
EMAIL_INTAKE_ADDRESS are downloaded or answered, and nothing in the mailbox is
marked, moved, or deleted. Email text, addresses, and tokens are never logged or
written to disk.
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import html
import imaplib
import json
import logging
import os
import re
import smtplib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email.message import EmailMessage
from email.utils import getaddresses, make_msgid
from html.parser import HTMLParser
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("email-agent")

ROOT = Path(__file__).resolve().parent


def load_env_file(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


load_env_file(ROOT / ".env")


def default_intake_address(address):
    """name@gmail.com -> name+nivaran@gmail.com, which reaches the same inbox."""
    name, _, domain = address.partition("@")
    return "{0}+nivaran@{1}".format(name, domain) if domain else ""


EMAIL_ADDRESS = os.environ.get("EMAIL_ADDRESS", "").strip().lower()
# Google shows app passwords in groups of four with spaces.
EMAIL_APP_PASSWORD = os.environ.get("EMAIL_APP_PASSWORD", "").replace(" ", "")
INTAKE_ADDRESS = (
    os.environ.get("EMAIL_INTAKE_ADDRESS", "").strip().lower() or default_intake_address(EMAIL_ADDRESS)
)
IMAP_HOST = os.environ.get("EMAIL_IMAP_HOST", "imap.gmail.com")
SMTP_HOST = os.environ.get("EMAIL_SMTP_HOST", "smtp.gmail.com")
API_BASE = os.environ.get("NIVARAN_API_BASE", "https://dq8boqvd8dkmu.cloudfront.net").rstrip("/")
SITE_URL = os.environ.get("CITIZEN_PUBLIC_URL", "https://dq8boqvd8dkmu.cloudfront.net").rstrip("/")
CHANNEL = os.environ.get("NIVARAN_CHANNEL", "APP").strip() or "APP"
STATE_FILE = Path(os.environ.get("EMAIL_STATE_FILE", str(ROOT / "state.json")))
POLL_SECONDS = max(10, int(os.environ.get("EMAIL_POLL_SECONDS", "20")))

API_TIMEOUT = 60
MAX_TEXT = 3000
MAX_PHOTOS = 3
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MIN_INLINE_PHOTO_BYTES = 20 * 1024
MAX_ATTEMPTS = 7
MAX_REPLIES_PER_DAY = 15
# Drafts live 24 hours on the server. Rebuild slightly earlier than that.
SESSION_SECONDS = 23 * 3600

_GRV_RE = re.compile(r"GRV-\d{4}-\d{6}", re.IGNORECASE)
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_MARATHI_HINT = re.compile(r"(आहे|नाही|मला|तुम्ही|कुठे|पाहिजे|तक्रार|रस्ता|पाणी|माझ्या|समोर)")
_LANGS = {"en", "hi", "mr"}
_YES = {
    "yes", "y", "yes submit", "yes please", "yes confirm", "confirm", "ok", "okay", "submit", "correct",
    "haan", "ha", "ho", "हाँ", "हां", "हा", "हो", "होय", "ठीक है", "ठीक आहे", "बरोबर", "सही", "सही है",
    "पुष्टि", "पुष्टी",
}
_CLOSINGS = (
    "thanks", "thank you", "regards", "best regards", "kind regards", "warm regards", "yours",
    "धन्यवाद", "आभार", "सादर", "आपला", "आपली", "आपका", "आपकी",
)
_PLAIN_SUBJECTS = {
    "", "hi", "hello", "complaint", "grievance", "help", "new complaint", "no subject", "(no subject)",
    "शिकायत", "तक्रार", "नमस्ते", "नमस्कार",
}

MSG = {
    "need_more": {
        "en": "Please reply with what the problem is, and where it is: the taluka and a nearby landmark.",
        "hi": "कृपया इस ईमेल के जवाब में लिखें कि समस्या क्या है और कहाँ है: तालुका और पास की कोई पहचान।",
        "mr": "कृपया या ईमेलला उत्तर देऊन समस्या काय आहे आणि कुठे आहे ते लिहा: तालुका आणि जवळची खूण.",
    },
    "location_help": {
        "en": "To give the location, write the taluka and the address or a nearby landmark. You can also paste a Google Maps link.",
        "hi": "स्थान बताने के लिए तालुका और पता या पास की कोई पहचान लिखें। आप Google Maps का लिंक भी भेज सकते हैं।",
        "mr": "ठिकाण सांगण्यासाठी तालुका आणि पत्ता किंवा जवळची खूण लिहा. तुम्ही Google Maps ची लिंकही पाठवू शकता.",
    },
    "pin_received": {
        "en": "I have the map location. Please reply with the address or a nearby landmark, so the team can find the exact spot.",
        "hi": "नक्शे का स्थान मिल गया। कृपया जवाब में पता या पास की कोई पहचान लिखें, ताकि टीम सही जगह पहुँच सके।",
        "mr": "नकाशावरील ठिकाण मिळाले. कृपया उत्तरात पत्ता किंवा जवळची खूण लिहा, म्हणजे टीम नेमक्या ठिकाणी पोहोचेल.",
    },
    "pin_failed": {
        "en": "I could not read the location from that map link.",
        "hi": "उस नक्शे के लिंक से स्थान नहीं पढ़ा जा सका।",
        "mr": "त्या नकाशाच्या लिंकमधून ठिकाण वाचता आले नाही.",
    },
    "review": {
        "en": "Please check your complaint:",
        "hi": "कृपया अपनी शिकायत जाँच लें:",
        "mr": "कृपया तुमची तक्रार तपासा:",
    },
    "problem": {"en": "Problem", "hi": "समस्या", "mr": "समस्या"},
    "place": {"en": "Place", "hi": "स्थान", "mr": "ठिकाण"},
    "details": {"en": "Details", "hi": "विवरण", "mr": "तपशील"},
    "photos": {"en": "Photos", "hi": "फोटो", "mr": "फोटो"},
    "confirm": {
        "en": "Reply YES to submit it. If something is wrong, reply with the correction.",
        "hi": "जमा करने के लिए जवाब में हाँ लिखें। कुछ गलत हो तो सही जानकारी लिखें।",
        "mr": "सबमिट करण्यासाठी उत्तरात हो लिहा. काही चुकीचे असेल तर योग्य माहिती लिहा.",
    },
    "add_photo": {
        "en": "Photos are optional. You can attach up to 3 to your reply.",
        "hi": "फोटो ज़रूरी नहीं है। चाहें तो जवाब के साथ 3 तक फोटो लगा सकते हैं।",
        "mr": "फोटो आवश्यक नाही. हवे असल्यास उत्तरासोबत 3 पर्यंत फोटो जोडू शकता.",
    },
    "photo_large": {
        "en": "One photo was larger than 5 MB, so it was not added.",
        "hi": "एक फोटो 5 MB से बड़ी थी, इसलिए नहीं जोड़ी गई।",
        "mr": "एक फोटो 5 MB पेक्षा मोठा होता, म्हणून जोडला नाही.",
    },
    "submitted": {
        "en": "Your complaint is registered.\n\nReference: {grv}\nTrack it here: {link}",
        "hi": "आपकी शिकायत दर्ज हो गई है।\n\nसंदर्भ: {grv}\nयहाँ स्थिति देखें: {link}",
        "mr": "तुमची तक्रार नोंदवली आहे.\n\nसंदर्भ: {grv}\nइथे स्थिती पाहा: {link}",
    },
    "status": {
        "en": "Complaint {grv}\nStatus: {status}\nTrack it here: {link}",
        "hi": "शिकायत {grv}\nस्थिति: {status}\nयहाँ देखें: {link}",
        "mr": "तक्रार {grv}\nस्थिती: {status}\nइथे पाहा: {link}",
    },
    "new_email": {
        "en": "To report a different problem, please send a new email instead of replying here.",
        "hi": "दूसरी समस्या बताने के लिए यहाँ जवाब देने के बजाय नया ईमेल भेजें।",
        "mr": "दुसरी समस्या सांगण्यासाठी इथे उत्तर देण्याऐवजी नवीन ईमेल पाठवा.",
    },
    "not_found": {
        "en": "No complaint was found for {grv}. Please check the reference number.",
        "hi": "{grv} के लिए कोई शिकायत नहीं मिली। कृपया संदर्भ संख्या जाँचें।",
        "mr": "{grv} साठी तक्रार सापडली नाही. कृपया संदर्भ क्रमांक तपासा.",
    },
    "error": {
        "en": "Your email could not be processed right now. Please send it again later, or use the website: {link}",
        "hi": "आपका ईमेल अभी संसाधित नहीं हो सका। कृपया थोड़ी देर बाद फिर भेजें, या वेबसाइट इस्तेमाल करें: {link}",
        "mr": "तुमच्या ईमेलवर आत्ता प्रक्रिया होऊ शकली नाही. कृपया नंतर पुन्हा पाठवा, किंवा वेबसाइट वापरा: {link}",
    },
    "footer": {
        "en": "Nivaran AI\nThis is an automatic reply. Reply to this email to continue.",
        "hi": "निवारण AI\nयह अपने आप भेजा गया जवाब है। आगे बढ़ने के लिए इसी ईमेल का जवाब दें।",
        "mr": "निवारण AI\nहे आपोआप पाठवलेले उत्तर आहे. पुढे जाण्यासाठी याच ईमेलला उत्तर द्या.",
    },
}


def t(key, lang, **kwargs):
    table = MSG[key]
    return (table.get(lang) or table["en"]).format(**kwargs)


def detect_lang(text):
    if _DEVANAGARI.search(text or ""):
        return "mr" if _MARATHI_HINT.search(text) else "hi"
    return "en"


def short_hash(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:32]


# --- Reading an email ------------------------------------------------------


class _TextFromHtml(HTMLParser):
    """Plain text from an HTML email, without the quoted earlier messages."""

    _BREAKS = {"br", "p", "div", "tr", "li", "h1", "h2", "h3"}
    _VOID = {"br", "img", "hr", "meta", "link", "input"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip = []

    def handle_starttag(self, tag, attrs):
        if self._skip:
            if tag not in self._VOID:
                self._skip.append(tag)
            return
        classes = (dict(attrs).get("class") or "").lower()
        if tag in {"blockquote", "style", "script", "head", "title"} or "gmail_quote" in classes:
            self._skip.append(tag)
            return
        if tag in self._BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self._skip:
            if tag in self._skip:
                while self._skip and self._skip.pop() != tag:
                    pass
            return
        if tag in {"p", "div", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(source):
    parser = _TextFromHtml()
    parser.feed(source or "")
    parser.close()
    return html.unescape("".join(parser.parts)).replace("\xa0", " ")


_QUOTE_END = re.compile(r"(wrote|लिखा|लिहिले|लिहिलं)\s*:\s*$", re.IGNORECASE)
_QUOTE_START = re.compile(
    r"^\s*(-{2,}\s*original message\s*-{2,}|_{10,}\s*$|from:\s.+@.+|sent from my .+|get outlook for .+)",
    re.IGNORECASE,
)
_YEAR = re.compile(r"\b20\d\d\b")


def strip_quoted(text):
    """Keep only what the citizen wrote in this message."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kept = []
    rest = []
    for index, line in enumerate(lines):
        if line.rstrip() == "--" or _QUOTE_START.match(line):
            break
        if _QUOTE_END.search(line):
            # The "On <date>, <name> wrote:" line is often wrapped onto two or three lines.
            if not _YEAR.search(line):
                for back in range(1, 3):
                    if len(kept) >= back and _YEAR.search(kept[-back]):
                        del kept[-back:]
                        break
            rest = lines[index + 1:]
            break
        if line.lstrip().startswith(">"):
            continue
        kept.append(line)
    cleaned = "\n".join(kept).strip()
    if not cleaned and rest:
        # The citizen answered below the quoted message.
        cleaned = "\n".join(line for line in rest if not line.lstrip().startswith(">")).strip()
    return re.sub(r"\n{3,}", "\n\n", cleaned)


def message_text(msg):
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
    except Exception:
        part = None
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, UnicodeError):
        content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if not isinstance(content, str):
        return ""
    if part.get_content_type() == "text/html":
        content = html_to_text(content)
    return strip_quoted(content)


def message_photos(msg):
    photos = []
    for part in msg.walk():
        if part.get_content_maintype() != "image":
            continue
        data = part.get_payload(decode=True) or b""
        # Small inline images are usually signature logos.
        if part.get_content_disposition() != "attachment" and len(data) < MIN_INLINE_PHOTO_BYTES:
            continue
        if data:
            photos.append((data, part.get_content_type()))
    return photos


def clean_subject(value):
    subject = re.sub(r"\s+", " ", str(value or "")).strip()
    while True:
        shorter = re.sub(r"^(re|fw|fwd)\s*:\s*", "", subject, flags=re.IGNORECASE)
        if shorter == subject:
            return subject
        subject = shorter


def single_sender(msg):
    """The one From address, or None when it is missing or ambiguous."""
    found = [(name, addr.strip().lower()) for name, addr in getaddresses(
        [str(value) for value in msg.get_all("From", [])]) if "@" in addr]
    return found[0] if len(found) == 1 else None


def is_for_intake(msg):
    values = []
    for header in ("To", "Cc", "Delivered-To"):
        values.extend(str(value) for value in msg.get_all(header, []))
    return bool(INTAKE_ADDRESS) and INTAKE_ADDRESS in {addr.strip().lower() for _, addr in getaddresses(values)}


def is_automatic(msg, sender):
    """Auto-replies, bounces, and newsletters must never be answered."""
    name = sender.partition("@")[0]
    if sender in {EMAIL_ADDRESS, INTAKE_ADDRESS}:
        return True
    if re.match(r"^(mailer-daemon|postmaster|no-?reply|do-?not-?reply|bounces?)\b", name):
        return True
    if str(msg.get("Auto-Submitted", "no")).strip().lower() != "no":
        return True
    if str(msg.get("Precedence", "")).strip().lower() in {"bulk", "list", "junk", "auto_reply"}:
        return True
    if str(msg.get("Return-Path", "")).strip() == "<>":
        return True
    return any(msg.get(h) for h in ("List-Id", "List-Unsubscribe", "X-Autoreply", "X-Autorespond"))


def _aligned(domain, sender_domain):
    domain = domain.strip(".").lower()
    return bool(domain) and (sender_domain == domain or sender_domain.endswith("." + domain)
                             or domain.endswith("." + sender_domain))


def sender_verified(msg, sender):
    """Trust the From address only when Gmail's own check says it is genuine."""
    results = [str(value) for value in msg.get_all("Authentication-Results", [])]
    if not results:
        return False
    # Gmail adds its result at the top. Anything lower could have been forged.
    value = re.sub(r'"[^"]*"', "", re.sub(r"\([^()]*\)", " ", results[0])).lower()
    parts = [part.strip() for part in value.split(";")]
    if not parts or parts[0].split()[:1] != ["mx.google.com"]:
        return False
    sender_domain = sender.rpartition("@")[2]
    checks = {}
    for part in parts[1:]:
        found = re.match(r"(dmarc|dkim|spf)=(\w+)", part)
        if found:
            checks.setdefault(found.group(1), []).append((found.group(2), part))
    if "dmarc" in checks:
        return any(
            result == "pass" and _aligned((re.search(r"header\.from=([\w.-]+)", part) or [0, ""])[1], sender_domain)
            for result, part in checks["dmarc"]
        )
    for result, part in checks.get("dkim", []):
        found = re.search(r"header\.(?:i=\S*@|d=)([\w.-]+)", part)
        if result == "pass" and found and _aligned(found.group(1), sender_domain):
            return True
    for result, part in checks.get("spf", []):
        found = re.search(r"smtp\.mailfrom=(?:\S*@)?([\w.-]+)", part)
        if result == "pass" and found and _aligned(found.group(1), sender_domain):
            return True
    return False


class Mail:
    """What the agent needs from one email."""

    def __init__(self, msg):
        self.name, self.sender = single_sender(msg) or ("", "")
        self.message_id = str(msg.get("Message-ID", "")).strip()
        self.references = str(msg.get("References", "")).strip()
        self.subject = clean_subject(msg.get("Subject"))
        self.text = message_text(msg)[:MAX_TEXT]
        self.photos = message_photos(msg)

    @property
    def is_yes(self):
        lines = [line.strip() for line in self.text.split("\n") if line.strip()]
        if not lines:
            return False

        def plain(line):
            return re.sub(r"\s+", " ", re.sub(r"[.!,।*_\"']+", " ", line)).strip().lower()

        if plain(lines[0]) not in _YES:
            return False
        name_words = set(plain(self.name).split())
        for line in lines[1:]:
            words = plain(line)
            if words.startswith(_CLOSINGS) and len(words.split()) <= 5:
                continue
            if words and set(words.split()) <= name_words:
                continue
            # "Yes, but the place is wrong" must not submit the complaint.
            return False
        return True


# --- Map links -------------------------------------------------------------

_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_NUM = r"(-?\d{1,3}\.\d+)"
_PIN_PATTERNS = (
    re.compile(r"!3d" + _NUM + r"!4d" + _NUM),
    re.compile(r"[?&](?:q|query|ll|destination)=(?:loc:)?" + _NUM + r",\s*\+?" + _NUM),
    re.compile(r"/(?:search|place)/" + _NUM + r",\s*\+?" + _NUM),
    re.compile(r"@" + _NUM + r"," + _NUM),
)
_SHORT_MAP_HOSTS = {"maps.app.goo.gl", "goo.gl"}


def _is_map_host(host):
    host = (host or "").lower()
    return host in _SHORT_MAP_HOSTS or bool(re.fullmatch(r"(www\.|maps\.)?google\.(com|co\.in)", host))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def expand_map_link(url):
    """Follow a short Google Maps link, but only ever to Google's own addresses."""
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(4):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or not _is_map_host(parsed.hostname):
            return ""
        if parsed.hostname not in _SHORT_MAP_HOSTS:
            return url
        try:
            opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).close()
            return url
        except urllib.error.HTTPError as exc:
            target = exc.headers.get("Location") if exc.code in (301, 302, 303, 307, 308) else None
            if not target:
                return ""
            url = urllib.parse.urljoin(url, target)
        except Exception:
            return ""
    return ""


def pin_from_url(url):
    decoded = urllib.parse.unquote(url)
    for pattern in _PIN_PATTERNS:
        found = pattern.search(decoded)
        if found:
            lat, lng = float(found.group(1)), float(found.group(2))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return lat, lng
    return None


def take_pin(text, expand=None):
    """Return (text without map links, pin or None, whether a map link was present)."""
    pin = None
    seen = False
    for raw in _URL_RE.findall(text or ""):
        url = raw.rstrip(".,;)")
        parsed = urllib.parse.urlparse(url)
        if not _is_map_host(parsed.hostname):
            continue
        if parsed.hostname not in _SHORT_MAP_HOSTS and "map" not in url.lower():
            continue
        seen = True
        text = text.replace(raw, " ")
        if parsed.hostname in _SHORT_MAP_HOSTS:
            url = (expand or expand_map_link)(url)
        pin = pin_from_url(url) or pin
    return re.sub(r"[ \t]{2,}", " ", text or "").strip(), pin, seen


# --- Intake API ------------------------------------------------------------


class ApiError(Exception):
    def __init__(self, status, detail=""):
        super().__init__("intake api returned {0}".format(status))
        self.status = status
        self.detail = detail

    @property
    def can_retry(self):
        return self.status >= 500 or self.status in (0, 408, 429)


class IntakeApi:
    def __init__(self, base=API_BASE):
        self.base = base

    def _call(self, method, path, payload=None, token=None, data=None, content_type=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=API_TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8", "replace")).get("detail")
            except (ValueError, AttributeError):
                detail = ""
            usable = isinstance(detail, str) and len(detail) < 240 and "<" not in detail
            raise ApiError(exc.code, detail if usable else "")
        except (OSError, ValueError):
            raise ApiError(0)

    def _draft(self, sess, action, method="POST", **kwargs):
        path = "/api/intake/session/{0}/{1}".format(urllib.parse.quote(sess["draft_id"]), action)
        return self._call(method, path, token=sess["stream_token"], **kwargs)

    def start(self, text, lang):
        return self._call("POST", "/api/intake/session/start", {
            "channel": CHANNEL,
            # A new ID each time: the draft's token is returned only once.
            "message_id": "email-" + uuid.uuid4().hex,
            "text": text,
            "language_code": lang,
            "transcript_source": "client_stt",
        })

    def reply(self, sess, text, message_id):
        return self._draft(sess, "reply", payload={"message_id": message_id, "text": text})

    def location(self, sess, pin):
        return self._draft(sess, "location", payload={"latitude": pin[0], "longitude": pin[1]})

    def photos_step(self, sess, action):
        return self._draft(sess, "attachments/" + action, payload={})

    def confirm(self, sess):
        return self._draft(sess, "confirm", payload={})

    def upload(self, sess, data, mime):
        boundary = uuid.uuid4().hex
        head = (
            "--{0}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"photo\"\r\n"
            "Content-Type: {1}\r\n\r\n"
        ).format(boundary, mime).encode("utf-8")
        body = head + data + "\r\n--{0}--\r\n".format(boundary).encode("utf-8")
        return self._draft(sess, "attachments", data=body,
                           content_type="multipart/form-data; boundary=" + boundary)

    def status(self, grv):
        try:
            return self._call("GET", "/api/grievances/" + urllib.parse.quote(grv))
        except ApiError as exc:
            if exc.status == 404:
                return None
            raise


# --- State kept on disk ----------------------------------------------------


class State:
    """Mailbox position, emails to retry, and finished threads (hashed). No email content."""

    def __init__(self, path=STATE_FILE):
        self.path = path
        self.uidvalidity = None
        self.last_uid = 0
        self.pending = {}
        self.submitted = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            self.uidvalidity = data.get("uidvalidity")
            self.last_uid = int(data.get("last_uid") or 0)
            self.pending = {int(uid): info for uid, info in (data.get("pending") or {}).items()}
            self.submitted = data.get("submitted") or {}

    def save(self):
        while len(self.submitted) > 2000:
            self.submitted.pop(next(iter(self.submitted)))
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({
            "uidvalidity": self.uidvalidity,
            "last_uid": self.last_uid,
            "pending": self.pending,
            "submitted": self.submitted,
        }), encoding="utf-8")
        os.chmod(str(temp), 0o600)
        temp.replace(self.path)


# --- The conversation ------------------------------------------------------


def action_types(resp):
    return {(a or {}).get("type") for a in (resp or {}).get("ui_actions") or [] if isinstance(a, dict)}


def track_link(grv):
    return SITE_URL + "/track?" + urllib.parse.urlencode({"id": grv})


def response_lang(resp, fallback):
    lang = str((resp or {}).get("detected_language") or "").strip().lower().split("-")[0]
    return lang if lang in _LANGS else fallback


def needs_yes(resp):
    return resp.get("status") == "AWAITING_CONFIRM" and not resp.get("missing_required_fields")


def compose(resp, lang, notes=()):
    """The reply body: either the summary to confirm, or the next question."""
    blocks = [note for note in notes if note]
    card = resp.get("draft_card") or {}
    if needs_yes(resp):
        lines = [t("review", lang), ""]
        # The locality often ends with the taluka already.
        place = ", ".join(dict.fromkeys(
            part.strip()
            for value in (card.get("broad_location_locality"), card.get("broad_location_taluka"))
            for part in (value or "").split(",") if part.strip()))
        photos = len(resp.get("attachments") or [])
        for key, value in (("problem", card.get("category_label")), ("place", place),
                           ("details", card.get("scrubbed_summary")), ("photos", photos or None)):
            if value:
                lines.append("{0}: {1}".format(t(key, lang), value))
        blocks.append("\n".join(lines))
        blocks.append(t("confirm", lang))
        if not photos:
            blocks.append(t("add_photo", lang))
        return "\n\n".join(blocks)

    wants_place = "REQUEST_LOCATION" in action_types(resp)
    if wants_place and card.get("latitude") is not None:
        # The app shows Google's address here. An email would store it, so ask in words.
        blocks.append(t("pin_received", lang))
        return "\n\n".join(blocks)
    questions = [str(q).strip() for q in resp.get("questions") or [] if str(q).strip()]
    blocks.append((resp.get("citizen_message") or "").strip() or "\n".join(questions) or t("need_more", lang))
    if wants_place:
        blocks.append(t("location_help", lang))
    return "\n\n".join(blocks)


class Conversation:
    """Turns one email into one reply. Drafts and their tokens stay in memory only."""

    def __init__(self, api, state):
        self.api = api
        self.state = state
        self.sessions = {}

    def answer(self, key, mail, earlier):
        """`earlier` returns this sender's previous emails in the thread, oldest first."""
        lang = detect_lang(mail.text or mail.subject)
        grv = self.state.submitted.get(key)
        if grv:
            return self._status(grv, lang) + "\n\n" + t("new_email", lang)
        sess = self.sessions.get(key)
        if sess and time.time() - sess["started"] > SESSION_SECONDS:
            sess = None
        if sess:
            try:
                return self._continue(key, sess, mail)
            except ApiError as exc:
                if exc.status not in (401, 403, 404, 409, 410):
                    raise
                log.info("draft is closed, rebuilding it from the thread")
        self.sessions.pop(key, None)
        return self._begin(key, mail, earlier())

    def _status(self, grv, lang):
        data = self.api.status(grv)
        if not data:
            return t("not_found", lang, grv=grv)
        status = str(data.get("status") or "").replace("_", " ")
        return t("status", lang, grv=grv, status=status, link=track_link(grv))

    def _begin(self, key, mail, earlier):
        mails = [m for m in earlier if not m.is_yes]
        if not mail.is_yes:
            mails.append(mail)
        text = "\n".join(m.text for m in mails if m.text)
        subject = (mails[0] if mails else mail).subject
        if subject.lower() not in _PLAIN_SUBJECTS and subject.lower() not in text.lower():
            text = subject + "\n" + text
        lang = detect_lang(text)
        found = _GRV_RE.search(text)
        if found:
            return self._status(found.group(0).upper(), lang)
        text, pin, linked = take_pin(text)
        if len(text) < 10:
            # A bare greeting. Asking here keeps it away from the API's spam limit.
            return t("need_more", lang)
        resp = self.api.start(text[-MAX_TEXT:], lang)
        if not resp.get("stream_token"):
            raise ApiError(0)
        sess = {
            "draft_id": resp["draft_id"], "stream_token": resp["stream_token"],
            "started": time.time(), "lang": response_lang(resp, lang),
        }
        self.sessions[key] = sess
        photos = [photo for m in mails for photo in m.photos]
        return self._finish_turn(sess, resp, pin, linked, photos)

    def _continue(self, key, sess, mail):
        resp = sess["resp"]
        photos, notes = mail.photos, []
        if needs_yes(resp):
            # This email may submit the complaint, and photos cannot be added after that.
            resp, notes = self._add_photos(sess, resp, photos)
            photos = []
            if mail.is_yes:
                return self._submitted(key, sess, self.api.confirm(sess), notes)
        text, pin, linked = take_pin(mail.text)
        if text:
            resp = self.api.reply(sess, text, "email-" + short_hash(mail.message_id))
            if resp.get("receipt"):
                # The API also submits on a longer approval, such as "please submit it".
                return self._submitted(key, sess, resp["receipt"], notes)
            sess["lang"] = response_lang(resp, sess["lang"])
        return self._finish_turn(sess, resp, pin, linked, photos, notes)

    def _submitted(self, key, sess, receipt, notes):
        grv = receipt["grievance_id"]
        self.state.submitted[key] = grv
        self.state.save()
        self.sessions.pop(key, None)
        return "\n\n".join(notes + [t("submitted", sess["lang"], grv=grv, link=track_link(grv))])

    def _finish_turn(self, sess, resp, pin, linked, photos, notes=()):
        notes = list(notes)
        lang = sess["lang"]
        if pin:
            try:
                resp = self.api.location(sess, pin)
            except ApiError as exc:
                if exc.can_retry or exc.status in (401, 403, 409, 410):
                    raise
                notes.append(exc.detail or t("pin_failed", lang))
        elif linked:
            notes.append(t("pin_failed", lang))
        resp, photo_notes = self._add_photos(sess, resp, photos)
        notes.extend(photo_notes)
        if "REQUEST_IMAGES" in action_types(resp):
            # Photos can still be attached to the YES reply, so this needs no email of its own.
            resp = self.api.photos_step(sess, "done" if resp.get("attachments") else "skip")
        sess["resp"] = resp
        return compose(resp, lang, notes)

    def _add_photos(self, sess, resp, photos):
        notes = []
        room = MAX_PHOTOS - len(resp.get("attachments") or [])
        for data, mime in photos[:max(0, room)]:
            if len(data) > MAX_PHOTO_BYTES:
                notes.append(t("photo_large", sess["lang"]))
                continue
            try:
                resp = self.api.upload(sess, data, mime)
            except ApiError as exc:
                if exc.can_retry or exc.status in (401, 403, 410):
                    raise
                if exc.detail:
                    notes.append(exc.detail)
        return resp, list(dict.fromkeys(notes))


# --- Mailbox ---------------------------------------------------------------


def build_reply(mail, body, lang):
    msg = EmailMessage()
    msg["From"] = "Nivaran AI <{0}>".format(EMAIL_ADDRESS)
    msg["To"] = mail.sender
    msg["Reply-To"] = INTAKE_ADDRESS
    msg["Subject"] = "Re: " + (mail.subject or "Nivaran")
    msg["Message-ID"] = make_msgid(domain=EMAIL_ADDRESS.partition("@")[2] or None)
    if mail.message_id:
        msg["In-Reply-To"] = mail.message_id
        msg["References"] = " ".join((mail.references.split() + [mail.message_id])[-20:])
    msg["Auto-Submitted"] = "auto-replied"
    msg["X-Auto-Response-Suppress"] = "All"
    msg.set_content(body + "\n\n--\n" + t("footer", lang) + "\n")
    return msg


def send_email(msg):
    with smtplib.SMTP_SSL(SMTP_HOST, 465, timeout=40) as smtp:
        smtp.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
        smtp.send_message(msg)


class Mailbox:
    """Read-only access to the inbox."""

    def __init__(self):
        self.imap = imaplib.IMAP4_SSL(IMAP_HOST, 993, timeout=60)
        self.imap.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
        self._ok(self.imap.select("INBOX", readonly=True))
        self.uidvalidity = int(self.imap.response("UIDVALIDITY")[1][0])

    @staticmethod
    def _ok(result):
        if result[0] != "OK":
            raise imaplib.IMAP4.error("mailbox command failed")
        return result[1]

    def close(self):
        try:
            self.imap.logout()
        except Exception:
            pass

    def _search(self, *criteria):
        data = self._ok(self.imap.uid("SEARCH", None, *criteria))
        return sorted(int(uid) for uid in (data[0] or b"").split())

    def newest_uid(self):
        return max(self._search("ALL") or [0])

    def uids_after(self, last_uid):
        self._ok(self.imap.noop())
        # "n:*" always includes the newest message, even when it is older than n.
        return [uid for uid in self._search("UID", "{0}:*".format(last_uid + 1)) if uid > last_uid]

    def thread_uids(self, thread_id):
        return self._search("X-GM-THRID", thread_id)

    def _fetch(self, uids, what):
        if not uids:
            return []
        data = self._ok(self.imap.uid("FETCH", ",".join(str(uid) for uid in uids), "(UID X-GM-THRID {0})".format(what)))
        rows = []
        for index, item in enumerate(data):
            if not isinstance(item, tuple):
                continue
            tail = data[index + 1] if index + 1 < len(data) and isinstance(data[index + 1], bytes) else b""
            meta = (item[0] + b" " + tail).decode("ascii", "replace")
            uid = re.search(r"\bUID (\d+)", meta)
            thread = re.search(r"X-GM-THRID (\d+)", meta)
            if uid:
                msg = email.message_from_bytes(item[1], policy=email.policy.default)
                rows.append((int(uid.group(1)), thread.group(1) if thread else "", msg))
        return rows

    def intake_uids(self, uids):
        """Check only the address lines, so personal mail is never downloaded."""
        found = []
        for start in range(0, len(uids), 100):
            rows = self._fetch(uids[start:start + 100], "BODY.PEEK[HEADER.FIELDS (TO CC DELIVERED-TO)]")
            found.extend(uid for uid, _, msg in rows if is_for_intake(msg))
        return found

    def read(self, uid):
        rows = self._fetch([uid], "BODY.PEEK[]")
        return rows[0] if rows else None


class Agent:
    def __init__(self, state=None, api=None, send=send_email):
        self.state = state or State()
        self.conversation = Conversation(api or IntakeApi(), self.state)
        self.send = send
        self.ready = {}
        self.sent_times = {}

    def poll(self, box):
        state = self.state
        if state.uidvalidity != box.uidvalidity:
            # First run: start from now, and leave all older mail alone.
            state.uidvalidity = box.uidvalidity
            state.last_uid = box.newest_uid()
            state.pending = {}
            state.save()
            log.info("starting from the newest email")
            return
        new = box.uids_after(state.last_uid)
        if new:
            for uid in box.intake_uids(new):
                state.pending[uid] = {"attempts": 0, "next": 0}
            state.last_uid = max(new)
            state.save()
        for uid in sorted(state.pending):
            if state.pending[uid]["next"] <= time.time():
                self._handle(box, uid)

    def _handle(self, box, uid):
        info = self.state.pending[uid]
        try:
            self._answer(box, uid)
        except (imaplib.IMAP4.abort, OSError) as exc:
            if not isinstance(exc, smtplib.SMTPException):
                raise  # Lost the mailbox connection. The email stays pending.
            self._retry_later(uid, info, exc)
            return
        except Exception as exc:
            self._retry_later(uid, info, exc)
            return
        self.state.pending.pop(uid, None)
        self.ready.pop(uid, None)
        self.state.save()

    def _retry_later(self, uid, info, exc):
        info["attempts"] += 1
        # Type only: the message could contain an address or email text.
        log.warning("email uid=%s attempt=%s failed: %s status=%s",
                    uid, info["attempts"], type(exc).__name__, getattr(exc, "status", "-"))
        if info["attempts"] > MAX_ATTEMPTS:
            self.state.pending.pop(uid, None)
            self.ready.pop(uid, None)
        else:
            info["next"] = time.time() + min(1800, 30 * 2 ** info["attempts"])
        self.state.save()

    def _answer(self, box, uid):
        if uid in self.ready:
            self._deliver(uid)  # The reply was written, but sending it failed.
            return
        row = box.read(uid)
        if not row:
            return
        _, thread_id, msg = row
        found = single_sender(msg)
        if not found or is_automatic(msg, found[1]):
            log.info("email uid=%s skipped: automatic", uid)
            return
        sender = found[1]
        if not sender_verified(msg, sender):
            log.info("email uid=%s skipped: sender not verified", uid)
            return
        if not self._under_limit(sender):
            log.warning("email uid=%s skipped: daily reply limit", uid)
            return
        mail = Mail(msg)
        key = short_hash(thread_id or mail.message_id, sender)
        lang = detect_lang(mail.text or mail.subject)
        try:
            body = self.conversation.answer(key, mail, lambda: self._earlier(box, uid, thread_id, sender))
            lang = (self.conversation.sessions.get(key) or {}).get("lang", detect_lang(body))
        except ApiError as exc:
            if exc.can_retry and self.state.pending[uid]["attempts"] < MAX_ATTEMPTS:
                raise
            body = exc.detail if exc.detail and not exc.can_retry else t("error", lang, link=SITE_URL)
        self.ready[uid] = (sender, build_reply(mail, body, lang))
        self._deliver(uid)

    def _deliver(self, uid):
        sender, reply = self.ready[uid]
        self.send(reply)
        self.sent_times.setdefault(sender, []).append(time.time())
        log.info("email uid=%s answered", uid)

    def _under_limit(self, sender):
        """Stops two automatic systems from answering each other forever."""
        recent = [at for at in self.sent_times.get(sender, []) if time.time() - at < 86400]
        self.sent_times[sender] = recent
        return len(recent) < MAX_REPLIES_PER_DAY

    def _earlier(self, box, uid, thread_id, sender):
        if not thread_id:
            return []
        mails = []
        for other in box.intake_uids([u for u in box.thread_uids(thread_id) if u < uid]):
            row = box.read(other)
            found = single_sender(row[2]) if row else None
            if found and found[1] == sender and not is_automatic(row[2], sender) and sender_verified(row[2], sender):
                mails.append(Mail(row[2]))
        return mails


def missing_settings():
    return [name for name, value in (
        ("EMAIL_ADDRESS", EMAIL_ADDRESS), ("EMAIL_APP_PASSWORD", EMAIL_APP_PASSWORD),
    ) if not value]


def check():
    """Try both logins without reading or sending any email."""
    Mailbox().close()
    print("Reading mail: OK")
    with smtplib.SMTP_SSL(SMTP_HOST, 465, timeout=40) as smtp:
        smtp.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
    print("Sending mail: OK")
    print("Complaints go to: " + INTAKE_ADDRESS)
    return 0


def run():
    agent = Agent()
    box = None
    delay = 5
    log.info("Nivaran email agent started")
    while True:
        try:
            if box is None:
                box = Mailbox()
                log.info("connected to the mailbox")
            agent.poll(box)
            delay = 5
            time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            log.info("stopped")
            return 0
        except Exception as exc:
            log.warning("mailbox connection failed: %s", type(exc).__name__)
            if box is not None:
                box.close()
                box = None
            time.sleep(delay)
            delay = min(600, delay * 2)


def main(argv):
    missing = missing_settings()
    if missing:
        print("Missing in services/email-agent/.env: " + ", ".join(missing))
        return 1
    if "--check" in argv:
        try:
            return check()
        except (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError):
            print("Gmail refused the login. Check the address, and use an App password, not the normal password.")
            return 1
    return run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
