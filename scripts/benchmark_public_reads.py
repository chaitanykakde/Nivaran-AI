"""Bounded read-only cloud workload; never files a grievance or invokes a model.

Reports observed latency/errors instead of inventing an operational service target.
Only the three fixed public routes below are requested. Run with authorized origins.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time
from urllib.parse import urlsplit

import httpx


def origin(value):
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or parts.path not in {"", "/"}
    ):
        raise argparse.ArgumentTypeError("Use a bare HTTPS origin")
    return value.rstrip("/")


def measure(client, label, url):
    began = time.perf_counter()
    result = {"endpoint": label, "passed": False}
    try:
        response = client.get(url)
        result["status"] = response.status_code
        result["passed"] = response.status_code == 200
        if label == "catalog" and result["passed"]:
            result["category_count"] = len(response.json()["categories"])
            result["passed"] = result["category_count"] > 0
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        # Never emit a request URL, response body or provider exception text.
        result["error"] = type(error).__name__
    result["milliseconds"] = round((time.perf_counter() - began) * 1000, 2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--citizen", type=origin, required=True)
    parser.add_argument("--officer", type=origin, required=True)
    parser.add_argument(
        "--duration", type=int, choices=range(5, 121), default=30, metavar="5..120"
    )
    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    endpoints = [
        ("citizen", args.citizen + "/"),
        ("officer", args.officer + "/"),
        ("catalog", args.citizen + "/api/reference/categories"),
    ]
    started = time.monotonic()
    rows = []
    with (
        httpx.Client(
            timeout=10,
            follow_redirects=False,
            trust_env=False,
            limits=httpx.Limits(max_connections=args.concurrency),
        ) as client,
        ThreadPoolExecutor(max_workers=args.concurrency) as pool,
    ):
        wave = 0
        while time.monotonic() - started < args.duration:
            jobs = [
                endpoints[(wave + index) % len(endpoints)]
                for index in range(args.concurrency)
            ]
            rows.extend(pool.map(lambda item: measure(client, *item), jobs))
            wave += args.concurrency
            time.sleep(0.5)
    summary = []
    for label, _ in endpoints:
        samples = [row for row in rows if row["endpoint"] == label]
        timings = sorted(row["milliseconds"] for row in samples)
        summary.append(
            {
                "endpoint": label,
                "requests": len(samples),
                "failures": sum(not row["passed"] for row in samples),
                "median_ms": timings[len(timings) // 2],
                "p95_ms": timings[max(0, math.ceil(len(timings) * 0.95) - 1)],
                "max_ms": timings[-1],
            }
        )
    report = {
        "scope": "Bounded concurrent public reads only; no AI latency, writes, continuous uptime or launch certification established",
        "concurrency": args.concurrency,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "requests": len(rows),
        "failures": sum(not row["passed"] for row in rows),
        "summary": summary,
        "samples": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2))
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "samples"}, indent=2
        )
    )
    raise SystemExit(bool(report["failures"]))


if __name__ == "__main__":
    main()
