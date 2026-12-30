"""Explicit configuration; never default to the public Nivaran backend."""
from __future__ import annotations

import os
import ipaddress
import socket
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


def local_relay_host(host):
    """Permit numeric loopback or a private address bound to this same machine."""
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    if address.is_loopback:
        return True
    if not address.is_private or address.is_unspecified or address.is_multicast:
        return False
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.bind((str(address), 0))
    except OSError:
        return False
    return True


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    webhook_secret: SecretStr
    assistant_id: str = Field(min_length=1)
    org_id: str = Field(min_length=1)
    backend_url: str = "http://127.0.0.1:8000"
    submission_enabled: bool = False
    backend_timeout_seconds: float = Field(default=20, ge=1, le=120)
    session_ttl_seconds: int = Field(default=1800, ge=60, le=3600)
    idle_ttl_seconds: int = Field(default=600, ge=30, le=1800)
    confirmation_ttl_seconds: int = Field(default=120, ge=10, le=300)
    max_sessions: int = Field(default=100, ge=1, le=1000)
    max_tools_per_call: int = Field(default=128, ge=4, le=512)
    legacy_url: str | None = None
    cutover_at: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_config(self):
        secret = self.webhook_secret.get_secret_value()
        if len(secret) < 32 or any(ch.isspace() for ch in secret) or not secret.isascii():
            raise ValueError("Webhook credential must be at least 32 non-whitespace ASCII characters")
        url = urlsplit(self.backend_url)
        loopback = url.hostname in {"127.0.0.1", "localhost", "::1"}
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or url.query or url.fragment or url.path not in {"", "/"}
                or (url.scheme == "http" and not loopback)):
            raise ValueError("Backend must be a bare HTTPS origin, or HTTP loopback for local use")
        if (self.legacy_url is None) != (self.cutover_at is None):
            raise ValueError("Legacy relay and cutover time must be configured together")
        if self.legacy_url:
            legacy = urlsplit(self.legacy_url)
            if (legacy.scheme != "http" or not local_relay_host(legacy.hostname)
                    or legacy.username or legacy.password or legacy.query or legacy.fragment
                    or legacy.path not in {"", "/"}):
                raise ValueError("Legacy relay must be a bare HTTP origin on this machine")
        return self

    @classmethod
    def from_env(cls):
        names = {
            "webhook_secret": "VAPI_WEBHOOK_SECRET", "assistant_id": "VAPI_ASSISTANT_ID",
            "org_id": "VAPI_ORG_ID", "backend_url": "VAPI_NIVARAN_BASE_URL",
            "submission_enabled": "VAPI_SUBMISSION_ENABLED",
            "backend_timeout_seconds": "VAPI_BACKEND_TIMEOUT_SECONDS",
            "session_ttl_seconds": "VAPI_SESSION_TTL_SECONDS",
            "idle_ttl_seconds": "VAPI_IDLE_TTL_SECONDS",
            "confirmation_ttl_seconds": "VAPI_CONFIRMATION_TTL_SECONDS",
            "max_sessions": "VAPI_MAX_SESSIONS", "max_tools_per_call": "VAPI_MAX_TOOLS_PER_CALL",
            "legacy_url": "VAPI_LEGACY_URL", "cutover_at": "VAPI_CUTOVER_AT",
        }
        try:
            return cls(**{key: os.environ[name] for key, name in names.items() if name in os.environ})
        except ValueError:
            # Pydantic errors can echo input values. Do not propagate configuration values.
            raise RuntimeError("Invalid Vapi configuration; check the adapter .env.example") from None
