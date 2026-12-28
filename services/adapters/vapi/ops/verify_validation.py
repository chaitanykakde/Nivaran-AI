"""Synthetic HTTP-only verification on the approved EC2 host. Never runs a Vapi call."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--runtime-file", default="/opt/nivaran/vapi-private/runtime.env")
    args = parser.parse_args()
    values = dict(line.split("=", 1) for line in Path(args.runtime_file).read_text().splitlines() if "=" in line)
    if values.get("VAPI_SUBMISSION_ENABLED") != "0" or values.get("VAPI_NIVARAN_BASE_URL") != "http://127.0.0.1:8003":
        raise SystemExit("Refusing synthetic intake checks outside the disabled isolated stub configuration")
    base = args.base_url.rstrip("/")
    if base not in {"http://172.31.42.122:8002", "https://dq8boqvd8dkmu.cloudfront.net"}:
        raise SystemExit("Unexpected validation destination")
    secret = values["VAPI_WEBHOOK_SECRET"]

    def send(message, auth=True):
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + secret
        request = Request(base + "/webhooks/vapi", data=json.dumps({"message": message}).encode(),
                          headers=headers, method="POST")
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read()
                if secret.encode() in body:
                    raise SystemExit("Unexpected credential reflection")
                return response.status, json.loads(body)
        except HTTPError as error:
            return error.code, {}

    def call():
        return {"id": str(uuid4()), "assistantId": values["VAPI_ASSISTANT_ID"], "orgId": values["VAPI_ORG_ID"],
                "type": "inboundPhoneCall", "createdAt": datetime.now(timezone.utc).isoformat()}

    first, other = call(), call()

    def tool(context, name, arguments=None, tool_id=None):
        status, body = send({"type": "tool-calls", "call": context, "toolCallList": [{
            "id": tool_id or str(uuid4()), "type": "function", "function": {
                "name": name, "arguments": arguments or {}}}]})
        if status != 200:
            raise SystemExit("Synthetic tool request failed with HTTP " + str(status))
        return body["results"][0]

    if send({"type": "status-update", "call": first, "status": "in-progress"}, auth=False)[0] != 401:
        raise SystemExit("Unauthenticated request was not rejected")
    tool_id = str(uuid4())
    initial = tool(first, "nivaran_start", {"text": "Synthetic delivery validation only"}, tool_id)
    if "result" not in initial or tool(first, "nivaran_start", {"text": "Synthetic delivery validation only"}, tool_id) != initial:
        raise SystemExit("Start/idempotency validation failed")
    if "result" not in tool(first, "nivaran_reply", {"text": "Synthetic test location"}):
        raise SystemExit("Reply validation failed")
    if "result" not in tool(first, "nivaran_edit", {"urgency": "MEDIUM"}):
        raise SystemExit("Edit validation failed")
    if "result" not in tool(first, "nivaran_review"):
        raise SystemExit("Review validation failed")
    if tool(other, "nivaran_confirm").get("error") != "fresh_explicit_caller_confirmation_required":
        raise SystemExit("Call isolation validation failed")
    if tool(first, "nivaran_confirm").get("error") != "fresh_explicit_caller_confirmation_required":
        raise SystemExit("Missing-consent guard failed")
    event = {"type": "transcript", "call": first, "role": "user", "transcriptType": "final",
             "timestamp": time.time() * 1000, "transcript": "Yes submit my grievance"}
    if send(event)[0] != 200:
        raise SystemExit("Synthetic transcript event was rejected")
    if tool(first, "nivaran_confirm").get("error") != "submission_disabled_pending_stub_validation":
        raise SystemExit("Final-consent or submission-disabled validation failed")
    for context in (first, other):
        if send({"type": "status-update", "call": context, "status": "ended"})[0] != 200:
            raise SystemExit("Call cleanup validation failed")
    print(json.dumps({"destination": base, "authentication": "passed", "start_reply_edit_review": "passed",
                      "idempotency": "passed", "call_isolation": "passed", "synthetic_final_consent": "passed",
                      "submission_disabled": True, "real_calls": 0, "real_grievances": 0}))


if __name__ == "__main__":
    main()
