"""Typed contracts for notice publication and the Planner's citation action."""
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, StringConstraints, field_validator, model_validator

from .verification import Confidence, Contract

NoticeType = Literal["OUTAGE_NOTICE", "SCHEDULE_ROUTINE", "POLICY_CHANGE", "FRAUD_ALERT"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
IST = ZoneInfo("Asia/Kolkata")
ADVISORY_DEPARTMENTS = frozenset({"D016", "D017", "D018", "D019"})
LOCKED_CATEGORIES = frozenset({"C010", "C017", "C018", "C026", "C030"})


def official_url(value: str) -> bool:
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        return (url.scheme == "https" and url.port in (443, None) and url.username is None
                and url.password is None and not url.fragment and host.isascii()
                and (host.endswith(".gov.in") or host in {"mahadiscom.in", "www.mahadiscom.in"}))
    except ValueError:
        return False


class NoticeSummary(Contract):
    is_citizen_relevant: bool
    notice_type: NoticeType | None = None
    department_ids: list[Annotated[str, Field(pattern=r"^D0(?:0[1-9]|1[0-9]|20)$")]] = Field(default_factory=list, max_length=20)
    category_ids: list[Annotated[str, Field(pattern=r"^C0(?:0[1-9]|[12][0-9]|30)$")]] = Field(default_factory=list, max_length=30)
    taluka_scope: list[Annotated[str, Field(pattern=r"^(ALL|T0(?:0[1-9]|1[0-6]))$")]] = Field(default_factory=list, max_length=16)
    title: ShortText
    summary_en: Summary | None = None
    citizen_next_steps: list[ShortText] = Field(default_factory=list, max_length=3)
    effective_from: date | None = None
    valid_until: date | None = None
    auto_resolve_eligible: bool = False
    confidence: Confidence

    @model_validator(mode="after")
    def validity_window(self):
        if self.effective_from and self.valid_until and self.valid_until < self.effective_from:
            raise ValueError("Notice validity ends before its start")
        return self

    def window(self):
        start = datetime.combine(self.effective_from, time.min, IST) if self.effective_from else None
        end = datetime.combine(self.valid_until + timedelta(days=1), time.min, IST) if self.valid_until else None
        return start, end


class NoticeResolution(Contract):
    tool: Literal["resolve_with_official_notice"]
    notice_ids: list[UUID] = Field(min_length=1, max_length=3)
    resolution_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    citizen_next_steps: list[ShortText] = Field(min_length=1, max_length=3)

    @field_validator("notice_ids")
    @classmethod
    def unique_ids(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Duplicate notice ID")
        return values


class VerifiedNotice(Contract):
    notice_id: UUID
    revision: int
    title: ShortText
    summary_en: Summary
    citizen_next_steps: list[ShortText]
    source_url: str

    @field_validator("source_url")
    @classmethod
    def approved_url(cls, value):
        if not official_url(value):
            raise ValueError("Expected an official HTTPS URL")
        return value
