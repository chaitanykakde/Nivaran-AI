#!/usr/bin/env python3
"""Live Component 2/3 production suite. Hits the deployed API and prints metrics."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from collections import defaultdict

API = os.environ.get("NIVARAN_API", "http://13.205.167.174:8000")


def req(method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=45) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"detail": raw}
        return exc.code, payload


def submit(text: str, followup: str, mid: str) -> dict:
    start = {}
    code = 0
    for attempt in range(6):
        code, start = req("POST", "/api/intake/session/start", {"channel": "WEB", "message_id": f"{mid}-{attempt}", "text": text})
        if code == 200:
            break
        time.sleep(8 * (attempt + 1))
    if code != 200:
        raise RuntimeError(f"start failed {code} {start}")
    draft_id, token = start["draft_id"], start["stream_token"]
    body = start
    for i in range(3):
        if body.get("status") == "AWAITING_CONFIRM":
            break
        code, body = req(
            "POST",
            f"/api/intake/session/{draft_id}/reply?stream_token={token}",
            {"message_id": f"{mid}-r{i}", "text": followup},
        )
        if code != 200:
            raise RuntimeError(f"reply failed {code} {body}")
    code, commit = req("POST", f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    if code != 200:
        raise RuntimeError(f"confirm failed {code} {commit} status={body.get('status')} missing={body.get('missing_required_fields')}")
    return commit


def wait_enriched(gids: list[str], timeout: float = 120.0) -> dict[str, dict]:
    deadline = time.time() + timeout
    found: dict[str, dict] = {}
    while time.time() < deadline and len(found) < len(gids):
        for gid in gids:
            if gid in found:
                continue
            code, body = req("GET", f"/api/grievances/{gid}")
            if code == 200 and body.get("status") in {"IN_REVIEW", "DISPUTED", "RESOLVED"}:
                found[gid] = body
        if len(found) < len(gids):
            time.sleep(2)
    return found


def officer_login(username: str, password: str) -> str:
    code, body = req("POST", "/api/officer/login", {"username": username, "password": password})
    if code != 200:
        raise RuntimeError(f"login failed {username} {code} {body}")
    return body["token"]


def incident_map(token: str) -> tuple[dict[str, str], dict[str, int]]:
    _, incidents = req("GET", "/api/officer/incidents", token=token)
    clusters: dict[str, str] = {}
    counts: dict[str, int] = {}
    for inc in incidents.get("incidents") or []:
        counts[inc["incident_code"]] = inc["member_count"]
        for g in inc.get("grievances") or []:
            clusters[g["grievance_id"]] = inc["incident_code"]
    return clusters, counts


def close_incident(token: str, incident_code: str, text: str) -> dict:
    code, body = req(
        "POST",
        f"/api/officer/incidents/{incident_code}/close",
        {"resolution_text": text},
        token=token,
    )
    return {"http": code, **body}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=str(int(time.time())))
    parser.add_argument("--password", default=os.environ.get("OFFICER_SEED_PASSWORD", "nivaran_officer_dev_only"))
    args = parser.parse_args()
    run = args.run_id
    report: dict = {"run_id": run, "failures": [], "tickets": {}, "checks": {}}

    variants = [
        ("exact-en", "Overhead water tank overflow flooding Nanded ward 12 lane since dawn, tank valve stuck open", "Nanded ward 12 tank lane"),
        ("exact-en-dup", "Overhead water tank overflow flooding Nanded ward 12 lane since dawn, tank valve stuck open", "Nanded ward 12 tank lane"),
        ("paraphrase-en", "Nanded ward 12 residents report the overhead drinking-water tank valve jammed open and the lane is flooded since morning", "Nanded ward 12"),
        ("hindi", "नांदेड वार्ड 12 में सुबह से ओवरहेड पानी की टंकी का वाल्व खुला रह गया है और गली में पानी भर गया है", "नांदेड वार्ड 12"),
        ("marathi", "नांदेड वॉर्ड १२ मध्ये पहाटेपासून ओव्हरहेड पाण्याच्या टाकीचा व्हॉल्व्ह उघडा राहिला असून गल्लीत पाणी साचले आहे", "नांदेड वॉर्ड १२"),
        ("locality", "Stuck-open overhead tank valve flooding the lane beside Nanded ward 12 municipal tank since early morning", "Nanded ward 12 slightly different lane"),
    ]
    commits = []
    for name, text, follow in variants:
        commit = submit(text, follow, f"{run}-{name}")
        commits.append((name, commit))
        report["tickets"][name] = commit["grievance_id"]

    gids = [c["grievance_id"] for _, c in commits]
    wait_enriched(gids, timeout=150)

    other_taluka = submit(
        "Overhead water tank overflow flooding Hadgaon town lane since dawn, tank valve stuck open",
        "Hadgaon tank lane",
        f"{run}-hadgaon",
    )
    other_cat = submit(
        "Street lights not working in Nanded ward 12 near the municipal tank since last night",
        "Nanded ward 12",
        f"{run}-lights",
    )
    borderline = submit(
        "Municipal water tanker arrived late in Nanded ward 12 this morning, residents queued for drinking water",
        "Nanded ward 12 tanker point",
        f"{run}-borderline",
    )
    proof = submit(
        "Please inspect the site and attach photo proof of the blocked drain in Nanded ward 12",
        "Nanded ward 12 drain",
        f"{run}-proof",
    )
    sensitive = []
    for cat_text, mid in (
        ("Exposed live wire hanging near Nanded ward 12 tank, electrical hazard", "c010"),
        ("Women safety harassment concern in Nanded ward 12, identity must stay hidden", "c017"),
        ("Child safety protection concern in Nanded school area, hide identity", "c018"),
        ("Immediate public safety threat in Nanded market, people in danger", "c026"),
        ("Confidential medical-service access concern at Nanded hospital", "c030"),
    ):
        sensitive.append(submit(cat_text, "Nanded", f"{run}-{mid}"))

    extra_ids = [
        other_taluka["grievance_id"],
        other_cat["grievance_id"],
        borderline["grievance_id"],
        proof["grievance_id"],
        *[s["grievance_id"] for s in sensitive],
    ]
    wait_enriched(extra_ids, timeout=150)
    report["tickets"]["hadgaon"] = other_taluka["grievance_id"]
    report["tickets"]["lights"] = other_cat["grievance_id"]
    report["tickets"]["borderline"] = borderline["grievance_id"]
    report["tickets"]["proof"] = proof["grievance_id"]
    report["tickets"]["sensitive"] = [s["grievance_id"] for s in sensitive]

    token = officer_login("officer.d002", args.password)
    clusters, counts = incident_map(token)
    nanded_codes = {clusters.get(gid) for gid in gids if clusters.get(gid)}
    report["nanded_incident_codes"] = sorted(c for c in nanded_codes if c)
    report["member_counts"] = {code: counts.get(code) for code in report["nanded_incident_codes"]}
    report["nanded_clustered_together"] = len(nanded_codes) == 1 and None not in nanded_codes
    if not report["nanded_clustered_together"]:
        report["failures"].append(f"nanded variants did not share one #INC: {sorted(nanded_codes)}")

    if clusters.get(other_taluka["grievance_id"]) in nanded_codes:
        report["failures"].append("Hadgaon lookalike merged into Nanded #INC")
    if clusters.get(other_cat["grievance_id"]) in nanded_codes:
        report["failures"].append("streetlight lookalike merged into water #INC")
    if clusters.get(borderline["grievance_id"]) in nanded_codes:
        report["failures"].append("borderline tanker complaint merged into tank-overflow #INC")

    d001 = officer_login("officer.d001", args.password)
    cross_code, cross_body = req(
        "POST",
        f"/api/officer/grievances/{gids[0]}/resolve",
        {"resolution_text": "cross department should fail"},
        token=d001,
    )
    report["cross_dept_http"] = cross_code
    if cross_code != 403:
        report["failures"].append(f"cross-department resolve expected 403 got {cross_code} {cross_body}")

    super_tok = officer_login("superadmin", args.password)
    code, analytics = req("GET", "/api/officer/analytics", token=super_tok)
    report["analytics_http"] = code
    report["analytics_readonly"] = analytics.get("read_only")
    for method in ("POST", "PATCH", "DELETE"):
        write_code, write_body = req(method, "/api/officer/analytics", token=super_tok)
        report[f"analytics_{method.lower()}_http"] = write_code
        if write_code != 405:
            report["failures"].append(f"superadmin {method} expected 405 got {write_code} {write_body}")

    first = commits[0][1]
    fb_code, fb = req(
        "POST",
        f"/api/grievances/{first['grievance_id']}/feedback",
        {"decision": "DISPUTE", "receipt_token": first["receipt_token"]},
    )
    report["dispute_http"] = fb_code
    report["dispute_status"] = fb.get("status")
    if fb.get("status") not in {"DISPUTED", "REOPENED"}:
        report["failures"].append(f"dispute status {fb.get('status')}")
    time.sleep(8)
    _, direct = req("GET", "/api/officer/direct-grievances", token=token)
    disputed_ids = {row["grievance_id"] for row in direct.get("grievances") or []}
    report["dispute_in_direct_queue"] = first["grievance_id"] in disputed_ids
    if first["grievance_id"] not in disputed_ids:
        report["failures"].append("disputed ticket missing from owning department direct queue")

    _, d002_direct = req("GET", "/api/officer/direct-grievances", token=token)
    sensitive_direct = {row["grievance_id"]: row for row in d002_direct.get("grievances") or []}
    # Sensitive tickets may belong to other departments; collect from superadmin-visible officer queues later via DB.

    spike_source = None
    if report["nanded_clustered_together"]:
        inc = report["nanded_incident_codes"][0]
        # Close remaining members except the disputed ticket, then resolve dispute via d002 after reopen path.
        close_body = close_incident(token, inc, "Ward 12 tank valve isolated and lane cleared")
        report["close_incident"] = close_body
        time.sleep(6)
        spike = submit(
            "Overhead water tank overflow flooding Nanded ward 12 lane again after repair, valve still leaking",
            "Nanded ward 12 tank lane",
            f"{run}-spike",
        )
        wait_enriched([spike["grievance_id"]], timeout=120)
        report["tickets"]["spike"] = spike["grievance_id"]
        spike_source = inc

    report["spike_prior_incident"] = spike_source
    report["sensitive_direct_sample"] = sorted(sensitive_direct)[:8]
    print(json.dumps(report, indent=2, default=str))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
