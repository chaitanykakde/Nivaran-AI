"""The operational read probe must not disclose URL credentials or error bodies."""

import argparse
import importlib.util
from pathlib import Path

import httpx
import pytest

spec = importlib.util.spec_from_file_location(
    "public_read_benchmark",
    Path(__file__).resolve().parents[3] / "scripts/benchmark_public_reads.py",
)
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com",
        "https://user:private@example.com",
        "https://example.com?token=private",
        "https://example.com/api",
        "https://example.com#private",
    ],
)
def test_public_probe_only_accepts_bare_https_origins(value):
    with pytest.raises(argparse.ArgumentTypeError) as failure:
        benchmark.origin(value)
    assert "private" not in str(failure.value)


def test_probe_reports_transport_class_without_request_secrets():
    def failed(request):
        raise httpx.ReadTimeout("private provider body with token", request=request)

    with httpx.Client(transport=httpx.MockTransport(failed)) as client:
        row = benchmark.measure(client, "citizen", "https://example.com/")
    assert not row["passed"] and row["error"] == "ReadTimeout"
    assert "private" not in str(row)


def test_successful_http_response_with_empty_catalog_is_a_failed_check():
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"categories": []})
        )
    ) as client:
        row = benchmark.measure(
            client, "catalog", "https://example.com/api/reference/categories"
        )
    assert row["status"] == 200 and row["category_count"] == 0 and not row["passed"]
