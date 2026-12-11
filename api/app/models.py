"""SQLAlchemy ORM models.

Design notes
- `posts` holds the *current* content; every generation/edit is also snapshotted
  in `post_versions` so the approval history always references an exact version.
- `publish_jobs` is the durable source of truth for background publishing. The
  queue (QStash in production, a polling worker locally) only *triggers* jobs;
  state, attempts and idempotency live here.
- `idempotency_key` is UNIQUE: one approved version of a post can be published to
  a platform at most once, no matter how many times a trigger is delivered.
"""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x], native_enum=False, length=32)


class Platform(enum.StrEnum):
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"


class Tone(enum.StrEnum):
    PROFESSIONAL = "professional"
    FRIENDLY = "friendly"
    PLAYFUL = "playful"
    INSPIRATIONAL = "inspirational"
    BOLD = "bold"
    INFORMATIVE = "informative"


class PostStatus(enum.StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    SCHEDULED = "scheduled"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    PARTIALLY_FAILED = "partially_failed"
    FAILED = "failed"


class VersionSource(enum.StrEnum):
    AI_GENERATED = "ai_generated"
    AI_REGENERATED = "ai_regenerated"
    USER_EDIT = "user_edit"


class ApprovalAction(enum.StrEnum):
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"
    REGENERATED = "regenerated"
    PUBLISH_REQUESTED = "publish_requested"


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    PROCESSING = "processing"
    PUBLISHED = "published"
    FAILED = "failed"


class AttemptOutcome(enum.StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    DUPLICATE_SKIPPED = "duplicate_skipped"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    businesses: Mapped[list[Business]] = relationship(back_populates="owner")


class Business(TimestampMixin, Base):
    __tablename__ = "businesses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    industry: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    website: Mapped[str | None] = mapped_column(String(255))
    location: Mapped[str | None] = mapped_column(String(160))
    # Facts the business can substantiate; the claim validator only allows these.
    verified_facts: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    default_tone: Mapped[Tone] = mapped_column(_enum(Tone, "tone"), default=Tone.FRIENDLY, nullable=False)

    owner: Mapped[User] = relationship(back_populates="businesses")
    posts: Mapped[list[Post]] = relationship(back_populates="business", cascade="all, delete-orphan")


class Post(TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (Index("ix_posts_business_status", "business_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))

    # brief
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    audience: Mapped[str] = mapped_column(String(300), nullable=False)
    tone: Mapped[Tone] = mapped_column(_enum(Tone, "tone"), nullable=False)
    platforms: Mapped[list[str]] = mapped_column(JSONType, nullable=False)
    extra_instructions: Mapped[str | None] = mapped_column(Text)

    # current content (mirrors latest post_versions row)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    caption: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hashtags: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    cta: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    platform_variants: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    image_prompt: Mapped[str | None] = mapped_column(Text)
    claim_flags: Mapped[list[dict]] = mapped_column(JSONType, nullable=False, default=list)

    status: Mapped[PostStatus] = mapped_column(
        _enum(PostStatus, "post_status"), default=PostStatus.DRAFT, nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approved_version: Mapped[int | None] = mapped_column(Integer)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Demo helper: forces the mock provider to fail so retries can be shown.
    simulate_failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    business: Mapped[Business] = relationship(back_populates="posts")
    versions: Mapped[list[PostVersion]] = relationship(
        back_populates="post", cascade="all, delete-orphan", order_by="PostVersion.version.desc()"
    )
    approval_events: Mapped[list[ApprovalEvent]] = relationship(
        back_populates="post", cascade="all, delete-orphan", order_by="ApprovalEvent.created_at.desc()"
    )
    jobs: Mapped[list[PublishJob]] = relationship(
        back_populates="post", cascade="all, delete-orphan", order_by="PublishJob.created_at.desc()"
    )


class PostVersion(Base):
    __tablename__ = "post_versions"
    __table_args__ = (UniqueConstraint("post_id", "version", name="uq_post_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    caption: Mapped[str] = mapped_column(Text, nullable=False)
    hashtags: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    cta: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    platform_variants: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    claim_flags: Mapped[list[dict]] = mapped_column(JSONType, nullable=False, default=list)
    source: Mapped[VersionSource] = mapped_column(_enum(VersionSource, "version_source"), nullable=False)
    instruction: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    post: Mapped[Post] = relationship(back_populates="versions")


class ApprovalEvent(Base):
    __tablename__ = "approval_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[ApprovalAction] = mapped_column(_enum(ApprovalAction, "approval_action"), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    post: Mapped[Post] = relationship(back_populates="approval_events")
    actor: Mapped[User | None] = relationship()


class PublishJob(TimestampMixin, Base):
    __tablename__ = "publish_jobs"
    __table_args__ = (Index("ix_publish_jobs_status_run_at", "status", "run_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    platform: Mapped[Platform] = mapped_column(_enum(Platform, "platform"), nullable=False)
    post_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus, "job_status"), nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(128))
    external_url: Mapped[str | None] = mapped_column(String(300))
    last_error: Mapped[str | None] = mapped_column(Text)
    queue_message_id: Mapped[str | None] = mapped_column(String(128))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    post: Mapped[Post] = relationship(back_populates="jobs")
    attempt_logs: Mapped[list[JobAttempt]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="JobAttempt.attempt_no"
    )


class JobAttempt(Base):
    __tablename__ = "job_attempts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publish_jobs.id", ondelete="CASCADE"), index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[AttemptOutcome] = mapped_column(_enum(AttemptOutcome, "attempt_outcome"), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    job: Mapped[PublishJob] = relationship(back_populates="attempt_logs")


class ProviderPublication(Base):
    """Ledger kept by the (mock) social provider: one row per idempotency key.

    Mirrors how real platforms dedupe on a client-supplied key, and guarantees the
    provider never creates two posts for the same key even under concurrent retries.
    """

    __tablename__ = "provider_publications"

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    platform: Mapped[Platform] = mapped_column(_enum(Platform, "platform"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    external_url: Mapped[str] = mapped_column(String(300), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
