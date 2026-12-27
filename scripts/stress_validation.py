#!/usr/bin/env python3
"""Validation stress test against a running Nivaran API.

Proves the grievance intake cannot take false inputs: a large battery of junk
(greetings in en/hi/mr, empty, gibberish, symbols, numbers) must NEVER get a
category or reach AWAITING_CONFIRM, while real complaints (en/hi/mr) must each
classify to the expected category. Exits non-zero if anything leaks or misses.

Usage: python3 scripts/stress_validation.py [BASE_URL]
       (default BASE_URL http://43.205.217.182:8000, or env NIVARAN_API)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("NIVARAN_API", "http://43.205.217.182:8000")).rstrip("/")


def start(text, lang=None):
    body = {"channel": "WEB", "message_id": str(uuid.uuid4()), "text": text}
    if lang:
        body["language_code"] = lang
    # Retry on 429 (per-IP rate limit) so the battery isn't starved — the limit
    # is a separate protection, not what this test is checking.
    for attempt in range(6):
        req = urllib.request.Request(BASE + "/api/intake/session/start",
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                time.sleep(float(e.headers.get("Retry-After") or 2) + 1)
                continue
            return {"_http": e.code}
    return {"_http": 429}


FALSE = ["", " ", "hi", "hey", "hello", "ok", "okay", "thanks", "yo", "test", "asdf", "hmm",
         "yes", "no", "a", "ab", "....", "!!!", "123", "9999999", "???", "   hi   ", "HELLO",
         "Hiiii", "k", "na", "nil", "null", "asdfgh", "qwerty", "zxcvbnm", "aaaaa", "hahaha",
         "lol", "blah blah", "idk", "nothing", "random words typed", "नमस्कार", "नमस्ते", "हाय",
         "धन्यवाद", "ठीक आहे", "हो", "ओके", "😀😀", "......!!", "mmmmmm", "test test test",
         "the issue", "there is a problem", "help", "please help", "complaint", "problem",
         "issue here", "good morning sir"]

VALID = [("water pipe is leaking badly on main road", None, "C003"),
         ("no streetlight in our area for a week", None, "C009"),
         ("garbage is not collected since 3 days", None, "C006"),
         ("big pothole on the road near school", None, "C001"),
         ("blocked drainage overflowing on the street", None, "C008"),
         ("पाण्याची पाईप गळत आहे", "mr", "C003"),
         ("सड़क पर बड़ा गड्ढा है", "hi", "C001"),
         ("ration shop not giving grain", None, "C025"),
         ("a woman is being harassed near the bus stand", None, "C017"),
         ("exposed live electric wire hanging on pole", None, "C010"),
         ("कचरा उचलला जात नाही", None, "C006"),
         ("नळाला पाणी येत नाही", "mr", "C004"),
         ("streetlight not working", None, "C009")]


def main():
    print(f"Stress-testing {BASE}\n")
    leaks = []
    for t in FALSE:
        r = start(t)
        cat = (r.get("draft_card") or {}).get("category_id")
        if cat is not None or r.get("status") == "AWAITING_CONFIRM":
            leaks.append((t, r.get("status"), cat))

    miss = []
    for t, lang, exp in VALID:
        r = start(t, lang)
        cat = (r.get("draft_card") or {}).get("category_id")
        if cat is None:
            miss.append((t, "UNCLASSIFIED"))
        elif cat != exp:
            miss.append((t, f"got {cat}, expected {exp}"))

    print(f"FALSE inputs : {len(FALSE)} tested, {len(leaks)} leaked (got a category / auto-confirmed)")
    for x in leaks:
        print("   LEAK:", x)
    print(f"VALID inputs : {len(VALID)} tested, {len(miss)} misclassified")
    for x in miss:
        print("   MISS:", x)

    ok = not leaks and not miss
    print("\nRESULT:", "PASS ✅  (no false inputs accepted; all real complaints classified)" if ok else "FAIL ❌")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
