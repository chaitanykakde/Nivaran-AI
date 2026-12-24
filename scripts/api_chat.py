#!/usr/bin/env python3
"""Interactive Nivaran AI API tester — chat with the live intake agent.

Type a complaint; the agent replies (category + questions). Keep answering until
it's ready, then confirm to get a #GRV + receipt. Ctrl-C to quit.
Usage: python3 scripts/api_chat.py   (override API: NIVARAN_API=http://host:port)
"""
import json
import os
import urllib.error
import urllib.request
import uuid

API = os.environ.get("NIVARAN_API", "http://43.205.217.182:8000")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except Exception:
            return e.code, {"detail": e.read().decode()[:200]}


def show_card(b):
    c = b.get("draft_card", {})
    print(f"  [status: {b.get('status')}]  category: {c.get('category_id')} {c.get('category_label') or ''}"
          f"  dept: {c.get('responsible_department_id')}  urgency: {c.get('urgency')}  privacy: {c.get('privacy_mode')}")
    if c.get("scrubbed_summary"):
        print(f"  summary (PII-scrubbed): {c['scrubbed_summary']}")
    for q in b.get("questions", []):
        print(f"  AGENT ASKS: {q}")


def main():
    print(f"=== Nivaran AI tester ({API}) ===")
    print("Describe a grievance (e.g. 'water pipe leaking near the market'). Ctrl-C to quit.\n")
    text = input("You: ").strip()
    st, b = call("POST", "/api/intake/session/start",
                 {"channel": "WEB", "message_id": str(uuid.uuid4()), "text": text})
    if st != 200:
        print("  ->", st, b); return
    draft_id, token = b["draft_id"], b["stream_token"]
    show_card(b)

    while True:
        status = b.get("status")
        if status == "AWAITING_CONFIRM":
            if input("\nConfirm this grievance? (y/n): ").strip().lower().startswith("y"):
                st, c = call("POST", f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
                if st == 200:
                    print(f"\n  ✅ SUBMITTED  {c['grievance_id']}")
                    print(f"  receipt_token (save this): {c['receipt_token']}")
                else:
                    print("  ->", st, c)
                return
            print("  (not confirmed) you can keep adding detail.")
        ans = input("\nYou: ").strip()
        if not ans:
            continue
        st, b = call("POST", f"/api/intake/session/{draft_id}/reply?stream_token={token}",
                     {"message_id": str(uuid.uuid4()), "text": ans})
        if st != 200:
            print("  ->", st, b); continue
        show_card(b)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nbye")
