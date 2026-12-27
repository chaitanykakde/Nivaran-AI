"""Normalized inbound event contract (Component 1 edge adapter).

Every channel (Web, App, and future WhatsApp) is mapped to a single
``InboundEvent`` so FastAPI and the intake agent never branch on channel.
Raw audio is never carried: ``text`` is already client-transcribed, and
``media_refs`` hold S3 object keys only (no bytes, never raw audio).
"""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from .enums import Channel, GeoSource, TranscriptSource

SCHEMA_VERSION = "1.0"


class MediaRef(BaseModel):
    """Reference to an already-uploaded media object (pre-signed S3 PUT)."""

    model_config = ConfigDict(extra="forbid")

    s3_key: str = Field(..., description="S3 object key, e.g. drafts/2026/12/img_88.jpg")
    media_type: str = Field(..., description="MIME type, e.g. image/jpeg")
    has_exif_gps: bool = Field(
        default=False, description="If true, backend prefers EXIF over manual location text."
    )


class GeoCoords(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float
    lng: float
    source: GeoSource


class AuthContext(BaseModel):
    """Null-equivalent for guests; populated only when logged in.

    ``session_user_ref`` is an opaque/encrypted reference and MUST never be
    placed into an LLM prompt or an observability trace.
    """

    model_config = ConfigDict(extra="forbid")

    is_authenticated: bool = False
    session_user_ref: str | None = None


class InboundEvent(BaseModel):
    """Normalized adapter contract for Web, App & future WhatsApp."""

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    schema_version: str = Field(default=SCHEMA_VERSION)
    channel: Channel
    message_id: str = Field(..., description="Unique client message id; used for idempotency dedup.")
    text: str | None = Field(default=None, description="Plain text or client-STT transcript.")
    transcript_source: TranscriptSource = TranscriptSource.CLIENT_STT
    language_code: str | None = Field(default=None, description="ISO hint: mr | hi | en")
    media_refs: list[MediaRef] = Field(default_factory=list)
    geo_coords: GeoCoords | None = None
    privacy_requested: bool = Field(
        default=False, description="True if citizen toggled Anonymous mode on the UI."
    )
    auth_context: AuthContext = Field(default_factory=AuthContext)
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def idempotency_key(self) -> str:
        """Deterministic dedup key: (channel, message_id)."""
        return f"{self.channel.value}:{self.message_id}"


__all__ = [
    "SCHEMA_VERSION",
    "MediaRef",
    "GeoCoords",
    "AuthContext",
    "InboundEvent",
]
