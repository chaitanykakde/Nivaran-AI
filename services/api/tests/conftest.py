"""Make the API package importable as top-level modules (main, domain, ...)."""

import os
import pathlib
import sys

# Effectively disable the global rate limiter for the shared-app tests (they make
# many requests from one client IP). The dedicated rate-limit test uses its own app.
os.environ["RATE_LIMIT_PER_MIN"] = "1000000"
os.environ.setdefault("JUNK_STRIKE_LIMIT", "1000")

API_DIR = pathlib.Path(__file__).resolve().parents[1]  # services/api
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
REPO = API_DIR.parents[1]
for extra in (REPO / "packages" / "catalog", REPO / "packages" / "db"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))
