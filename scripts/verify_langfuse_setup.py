"""Authenticate with Langfuse and send a private synthetic onboarding trace."""

from __future__ import annotations

import os

from langfuse import Langfuse


def main() -> None:
    keys = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
    config = {key: os.getenv(key, "").strip() for key in keys}
    missing = [key for key in keys if not config[key]]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))
    client = Langfuse(
        public_key=config[keys[0]],
        secret_key=config[keys[1]],
        base_url=config[keys[2]],
        timeout=8,
    )
    if not client.auth_check():
        raise SystemExit("Langfuse did not authenticate the supplied key pair and base URL.")
    with client.start_as_current_observation(
        as_type="span",
        name="nivaran.setup_check",
        metadata={"synthetic": True},
        output={"setup_check": "ok"},
    ):
        trace_id = client.get_current_trace_id()
    client.flush()
    url = client.get_trace_url(trace_id=trace_id)
    print("Synthetic trace submitted:", url or trace_id)


if __name__ == "__main__":
    main()
