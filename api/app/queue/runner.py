"""Job execution: atomic claim → publish → record attempt → succeed / back off / fail.

Safe under duplicate delivery and concurrent workers:
1. Claim is a single conditional UPDATE (status in queued/scheduled AND due) —
   only one caller can win; everybody else gets "skipped".
2. The provider dedupes on the job's idempotency key, so even a crash between
   "provider published" and "job marked published" cannot double-post.
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AttemptOutcome,
    JobAttempt,
    JobStatus,
    Post,
    PostStatus,
    PublishJob,
)
from app.providers.base import ProviderError
from app.providers.mock import get_provider
from app.queue.base import safe_enqueue
from app.services.formatting import format_for_platform

log = logging.getLogger(__name__)

CLAIMABLE = (JobStatus.QUEUED, JobStatus.SCHEDULED)
EARLY_TOLERANCE = timedelta(seconds=5)


def backoff_seconds(attempt: int) -> int:
    """30s, 2m, 8m, … (exponential, base configurable)."""
    return get_settings().job_backoff_base_seconds * (4 ** max(0, attempt - 1))


def dedup_id(job: PublishJob, suffix: str = "") -> str:
    return f"{job.idempotency_key[:40]}-a{job.attempts}{suffix}"


def claim(db: Session, job_id: uuid.UUID) -> bool:
    now = datetime.now(UTC)
    claimed = db.execute(
        update(PublishJob)
        .where(
            PublishJob.id == job_id,
            PublishJob.status.in_(CLAIMABLE),
            PublishJob.run_at <= now + EARLY_TOLERANCE,
        )
        .values(status=JobStatus.PROCESSING, locked_at=now, attempts=PublishJob.attempts + 1, updated_at=now)
        .returning(PublishJob.id)
    ).scalar()
    db.commit()
    return claimed is not None


def run_job(db: Session, job_id: uuid.UUID) -> str:
    """Execute one job. Returns: published | duplicate | retrying | failed | skipped."""
    if not claim(db, job_id):
        log.info("job %s not claimable (already handled, not due, or duplicate delivery)", job_id)
        return "skipped"

    job = db.get(PublishJob, job_id)
    post = db.get(Post, job.post_id)
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    variant = format_for_platform(job.platform, post.caption, post.cta, post.hashtags)
    try:
        result = get_provider().publish(
            db,
            platform=str(job.platform),
            text=variant["text"],
            idempotency_key=job.idempotency_key,
            force_failure=post.simulate_failure,
        )
    except Exception as exc:  # provider or unexpected error → retry policy
        transient = exc.transient if isinstance(exc, ProviderError) else True
        db.rollback()
        return _handle_failure(db, job, post, str(exc), transient, started, t0)

    now = datetime.now(UTC)
    job.status = JobStatus.PUBLISHED
    job.external_id = result.external_id
    job.external_url = result.external_url
    job.published_at = now
    job.locked_at = None
    job.last_error = None
    db.add(
        JobAttempt(
            job_id=job.id,
            attempt_no=job.attempts,
            outcome=AttemptOutcome.DUPLICATE_SKIPPED if result.duplicate else AttemptOutcome.SUCCESS,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            started_at=started,
            finished_at=now,
        )
    )
    db.flush()
    refresh_post_status(db, post)
    db.commit()
    log.info("job %s published to %s (%s)", job.id, job.platform, job.external_id)
    return "duplicate" if result.duplicate else "published"


def _handle_failure(
    db: Session, job: PublishJob, post: Post, error: str, transient: bool, started, t0
) -> str:
    job = db.get(PublishJob, job.id)
    post = db.get(Post, post.id)
    now = datetime.now(UTC)
    db.add(
        JobAttempt(
            job_id=job.id,
            attempt_no=job.attempts,
            outcome=AttemptOutcome.FAILURE,
            error=error[:1000],
            duration_ms=int((time.perf_counter() - t0) * 1000),
            started_at=started,
            finished_at=now,
        )
    )
    job.last_error = error[:1000]
    job.locked_at = None
    if transient and job.attempts < job.max_attempts:
        delay = backoff_seconds(job.attempts)
        job.status = JobStatus.QUEUED
        job.run_at = now + timedelta(seconds=delay)
        db.flush()
        refresh_post_status(db, post)
        db.commit()
        job.queue_message_id = safe_enqueue(job.id, job.run_at, dedup_id(job)) or job.queue_message_id
        db.commit()
        log.warning("job %s attempt %s failed, retrying in %ss: %s", job.id, job.attempts, delay, error)
        return "retrying"
    job.status = JobStatus.FAILED
    db.flush()
    refresh_post_status(db, post)
    db.commit()
    log.error("job %s failed permanently after %s attempts: %s", job.id, job.attempts, error)
    return "failed"


def refresh_post_status(db: Session, post: Post) -> None:
    """Roll job states up to the post."""
    statuses = list(db.scalars(select(PublishJob.status).where(PublishJob.post_id == post.id)))
    if not statuses:
        return
    pending = {JobStatus.QUEUED, JobStatus.PROCESSING, JobStatus.SCHEDULED}
    if all(s == JobStatus.PUBLISHED for s in statuses):
        post.status = PostStatus.PUBLISHED
        post.published_at = post.published_at or datetime.now(UTC)
    elif any(s in pending for s in statuses):
        only_waiting = all(s in {JobStatus.SCHEDULED, JobStatus.PUBLISHED} for s in statuses)
        post.status = PostStatus.SCHEDULED if only_waiting else PostStatus.PUBLISHING
    elif any(s == JobStatus.PUBLISHED for s in statuses):
        post.status = PostStatus.PARTIALLY_FAILED
    else:
        post.status = PostStatus.FAILED


def sweep(db: Session, *, reenqueue_due: bool) -> dict:
    """Safety net, run every 5 minutes (QStash schedule) and daily (Vercel Cron).

    - Releases jobs stuck in `processing` (worker crashed mid-flight).
    - (QStash mode) re-enqueues due jobs whose trigger was lost (enqueue failed).
    """
    s = get_settings()
    now = datetime.now(UTC)
    released = 0
    stuck = db.scalars(
        select(PublishJob).where(
            PublishJob.status == JobStatus.PROCESSING,
            PublishJob.locked_at < now - timedelta(seconds=s.job_stuck_after_seconds),
        )
    ).all()
    for job in stuck:
        job.locked_at = None
        job.last_error = "Released by sweeper: processing timed out"
        job.status = JobStatus.QUEUED if job.attempts < job.max_attempts else JobStatus.FAILED
        job.run_at = now
        refresh_post_status(db, job.post)
        released += 1
    db.commit()

    reenqueued = 0
    if reenqueue_due:
        overdue = db.scalars(
            select(PublishJob).where(
                PublishJob.status.in_(CLAIMABLE), PublishJob.run_at <= now - timedelta(seconds=60)
            )
        ).all()
        bucket = now.strftime("%Y%m%d%H%M")
        for job in overdue:
            mid = safe_enqueue(job.id, now, dedup_id(job, f"-s{bucket}"))
            if mid:
                job.queue_message_id = mid
                reenqueued += 1
        db.commit()
    return {"released_stuck": released, "reenqueued": reenqueued}


def due_job_ids(db: Session, limit: int = 10) -> list[uuid.UUID]:
    """Used by the local polling worker. SKIP LOCKED lets several workers poll safely."""
    now = datetime.now(UTC)
    rows = db.scalars(
        select(PublishJob.id)
        .where(PublishJob.status.in_(CLAIMABLE), PublishJob.run_at <= now)
        .order_by(PublishJob.run_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    db.commit()
    return list(rows)
