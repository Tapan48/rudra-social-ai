"""Pydantic request/response schemas (API contract + validation)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models import (
    ApprovalAction,
    AttemptOutcome,
    JobStatus,
    Platform,
    PostStatus,
    Tone,
    VersionSource,
)

# Platform constraints (documented Meta limits)
PLATFORM_LIMITS: dict[str, dict[str, int]] = {
    Platform.INSTAGRAM: {"caption_max": 2200, "hashtags_max": 30},
    Platform.FACEBOOK: {"caption_max": 5000, "hashtags_max": 30},
}


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserOut(ORM):
    id: uuid.UUID
    email: str
    name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


# ---------- businesses ----------
def _clean_facts(v: list[str]) -> list[str]:
    seen, out = set(), []
    for f in (x.strip() for x in v):
        if f and f.lower() not in seen:
            seen.add(f.lower())
            out.append(f)
    return out


class BusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    industry: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    website: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=160)
    verified_facts: list[str] = Field(default_factory=list, max_length=50)
    default_tone: Tone = Tone.FRIENDLY

    @field_validator("verified_facts")
    @classmethod
    def _facts(cls, v: list[str]) -> list[str]:
        return _clean_facts(v)


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    website: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=160)
    verified_facts: list[str] | None = Field(default=None, max_length=50)
    default_tone: Tone | None = None

    @field_validator("verified_facts")
    @classmethod
    def _facts(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_facts(v)


class BusinessOut(ORM):
    id: uuid.UUID
    name: str
    industry: str
    description: str
    website: str | None
    location: str | None
    verified_facts: list[str]
    default_tone: Tone
    created_at: datetime


# ---------- posts ----------
class ClaimFlag(BaseModel):
    text: str
    reason: str
    severity: Literal["low", "medium", "high"]
    source: Literal["rules", "ai"] = "rules"


class PlatformVariant(BaseModel):
    caption: str
    hashtags: list[str] = Field(default_factory=list)


def _norm_hashtags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = t.strip().lstrip("#").replace(" ", "")
        if t and ("#" + t).lower() not in {o.lower() for o in out}:
            out.append("#" + t)
    return out


def _validate_platform_content(caption: str, hashtags: list[str], platforms: list[str]) -> None:
    for p in platforms:
        lim = PLATFORM_LIMITS[Platform(p)]
        full_len = len(caption) + sum(len(h) + 1 for h in hashtags)
        if full_len > lim["caption_max"]:
            raise ValueError(f"Content exceeds the {p} limit of {lim['caption_max']} characters")
        if len(hashtags) > lim["hashtags_max"]:
            raise ValueError(f"{p} allows at most {lim['hashtags_max']} hashtags")


class GenerateIn(BaseModel):
    business_id: uuid.UUID
    topic: str = Field(min_length=3, max_length=300)
    audience: str = Field(min_length=3, max_length=300)
    tone: Tone
    platforms: list[Platform] = Field(min_length=1, max_length=2)
    extra_instructions: str | None = Field(default=None, max_length=1000)

    @field_validator("platforms")
    @classmethod
    def _dedupe(cls, v: list[Platform]) -> list[Platform]:
        return list(dict.fromkeys(v))


class RegenerateIn(BaseModel):
    instruction: str | None = Field(default=None, max_length=1000)


class PostEditIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    caption: str = Field(min_length=1, max_length=5000)
    hashtags: list[str] = Field(default_factory=list, max_length=60)
    cta: str = Field(default="", max_length=300)
    platforms: list[Platform] | None = Field(default=None, min_length=1, max_length=2)

    @field_validator("hashtags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return _norm_hashtags(v)


class ApprovalIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class RejectIn(BaseModel):
    comment: str = Field(min_length=3, max_length=1000, description="Reason for rejection")


class PublishIn(BaseModel):
    mode: Literal["now", "schedule"]
    scheduled_at: datetime | None = None
    platforms: list[Platform] | None = Field(default=None, min_length=1, max_length=2)

    @model_validator(mode="after")
    def _check_schedule(self) -> PublishIn:
        from datetime import UTC, timedelta

        if self.mode == "schedule":
            if self.scheduled_at is None:
                raise ValueError("scheduled_at is required when mode is 'schedule'")
            if self.scheduled_at.tzinfo is None:
                raise ValueError("scheduled_at must include a timezone offset (ISO 8601)")
            now = datetime.now(UTC)
            if self.scheduled_at <= now + timedelta(seconds=30):
                raise ValueError("scheduled_at must be at least 30 seconds in the future")
            if self.scheduled_at > now + timedelta(days=90):
                raise ValueError("scheduled_at cannot be more than 90 days ahead")
        elif self.scheduled_at is not None:
            raise ValueError("scheduled_at must be omitted when mode is 'now'")
        return self


class SimulateFailureIn(BaseModel):
    enabled: bool


class PostVersionOut(ORM):
    id: uuid.UUID
    version: int
    title: str
    caption: str
    hashtags: list[str]
    cta: str
    platform_variants: dict
    claim_flags: list[dict]
    source: VersionSource
    instruction: str | None
    created_at: datetime


class ApprovalEventOut(ORM):
    id: uuid.UUID
    version: int
    action: ApprovalAction
    comment: str | None
    actor_name: str | None = None
    created_at: datetime


class JobAttemptOut(ORM):
    attempt_no: int
    outcome: AttemptOutcome
    error: str | None
    duration_ms: int | None
    started_at: datetime
    finished_at: datetime


class JobOut(ORM):
    id: uuid.UUID
    post_id: uuid.UUID
    platform: Platform
    post_version: int
    status: JobStatus
    run_at: datetime
    attempts: int
    max_attempts: int
    idempotency_key: str
    external_id: str | None
    external_url: str | None
    last_error: str | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobDetailOut(JobOut):
    attempt_logs: list[JobAttemptOut] = []
    post_title: str | None = None


class PostOut(ORM):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str | None = None
    topic: str
    audience: str
    tone: Tone
    platforms: list[Platform]
    extra_instructions: str | None
    title: str
    caption: str
    hashtags: list[str]
    cta: str
    platform_variants: dict
    image_prompt: str | None
    claim_flags: list[dict]
    status: PostStatus
    version: int
    approved_version: int | None
    scheduled_at: datetime | None
    published_at: datetime | None
    simulate_failure: bool
    created_at: datetime
    updated_at: datetime


class PostDetailOut(PostOut):
    versions: list[PostVersionOut] = []
    approval_events: list[ApprovalEventOut] = []
    jobs: list[JobDetailOut] = []


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class DashboardOut(BaseModel):
    totals: dict[str, int]
    posts_by_status: dict[str, int]
    jobs_by_status: dict[str, int]
    publish_trend: list[dict]
    upcoming: list[PostOut]
    recent_jobs: list[JobDetailOut]
