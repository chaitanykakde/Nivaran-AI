# Public read workload and intake protection

`scripts/benchmark_public_reads.py` requests only the citizen page, officer page,
and category catalog. Duration is bounded to 5–120 seconds and concurrency to
1–4. It sends no complaint, model request or officer mutation. Reports contain
status/latency and error classes; response content and exception text are omitted.

Before the change, four concurrent reads over 120.98 seconds made 440 requests.
All 147 citizen and 147 officer page requests succeeded. Of 146 category reads,
33 returned HTTP 429. This was the shared per-IP allowance, not an upstream 500.
It demonstrates that browsing could consume the same allowance as intake turns.

The API now gives the three exact reference-data GET endpoints a separate quota
(default 240/minute). Their traffic cannot consume the protected operations quota
(default unchanged). Exceeding either quota still returns 429/Retry-After. POSTs
and other paths remain in the operations bucket. Health and its `/api/health`
alias do not consume either quota. Seven read-probe and nine input-guard checks,
plus full regression (1,116 passed, 43 optional skips), passed locally.

The exact cloud image 00adf4f passed release and full disposable-schema workflow
gates. It serves the public API through a parallel CloudFront-only origin on port
8009. The previous API remains available. This middleware release left all eight
background agent/worker processes running their verified notice-aware image
5c4ad3d. Voice separately runs bridge b19dba9 on its private VPC origin; API/MCP/
voice distribution routes were preserved.

All 35 officer API checks passed after the API switch. A synthetic unsubmitted
real-model intake request during verification returned C003, the portal reply
preference and the current required `recurring` question in 3.706 seconds. The
following matched cloud workload result is recorded after it finishes. This read
probe does not establish model accuracy, maximum capacity or continuous uptime.

Matched rerun after the deployment: four concurrent reads over 120.03 seconds
made **424 requests with zero failures** (142 citizen, 141 officer, 141 catalog).
Median/p95 observed times in milliseconds were citizen 565.81/620.74, officer
563.70/631.20 and catalog 301.94/597.21. One catalog sample took 4,594.49 ms; the
small workload is not evidence of a strict maximum-latency guarantee. The original
33 throttled responses remain recorded in the before report. No limiter was
disabled to obtain the passing rerun.
