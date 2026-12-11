"""Turn an approved post into durable publish jobs (one per platform)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import Conflict, Unprocessable
from app.models import ApprovalAction, ApprovalEvent, JobStatus, Post, PublishJob, User
from app.queue import runner
from app.queue.base import safe_enqueue
from app.schemas import PublishIn
from app.services.approval_service import ensure_publishable


def idempotency_key(post: Post, platform: str) -> str:
    """Same post + platform + approved version ⇒ same key ⇒ published at most once."""
    return hashlib.sha256(f"{post.id}:{platform}:v{post.version}".encode()).hexdigest()


def request_publish(db: Session, user: User, post: Post, body: PublishIn) -> tuple[Post, list[PublishJob]]:
    ensure_publishable(post)
    platforms = [str(p) for p in (body.platforms or post.platforms)]
    unknown = set(platforms) - set(post.platforms)
    if unknown:
        raise Unprocessable(
            "PLATFORM_NOT_IN_POST", f"Post was not prepared for: {', '.join(sorted(unknown))}"
        )

    now = datetime.now(UTC)
    run_at = body.scheduled_at.astimezone(UTC) if body.mode == "schedule" else now
    s = get_settings()

    created: list[PublishJob] = []
    for platform in platforms:
        key = idempotency_key(post, platform)
        if db.scalar(select(PublishJob.id).where(PublishJob.idempotency_key == key)):
            continue  # this version is already queued/published for this platform
        job = PublishJob(
            post_id=post.id,
            platform=platform,
            post_version=post.version,
            status=JobStatus.SCHEDULED if body.mode == "schedule" else JobStatus.QUEUED,
            run_at=run_at,
            max_attempts=s.job_max_attempts,
            idempotency_key=key,
        )
        db.add(job)
        created.append(job)

    if not created:
        raise Conflict(
            "DUPLICATE_PUBLISH",
            "This version has already been queued or published on the selected platforms.",
        )

    post.scheduled_at = run_at if body.mode == "schedule" else None
    db.add(
        ApprovalEvent(
            post_id=post.id,
            version=post.version,
            action=ApprovalAction.PUBLISH_REQUESTED,
            actor_id=user.id,
            comment=f"{body.mode}: {', '.join(platforms)}"
            + (f" at {run_at.isoformat(timespec='minutes')}" if body.mode == "schedule" else ""),
        )
    )
    db.flush()
    runner.refresh_post_status(db, post)
    db.commit()  # commit BEFORE enqueueing so the worker always finds the row

    for job in created:
        job.queue_message_id = safe_enqueue(job.id, job.run_at, runner.dedup_id(job))
    db.commit()
    return post, created


def retry_job(db: Session, job: PublishJob) -> PublishJob:
    if job.status != JobStatus.FAILED:
        raise Conflict("JOB_NOT_FAILED", f"Only failed jobs can be retried (job is '{job.status}')")
    s = get_settings()
    job.status = JobStatus.QUEUED
    job.run_at = datetime.now(UTC)
    job.max_attempts = job.attempts + s.job_max_attempts  # fresh retry budget
    job.locked_at = None
    db.flush()
    runner.refresh_post_status(db, job.post)
    db.commit()
    job.queue_message_id = safe_enqueue(job.id, job.run_at, runner.dedup_id(job, "-manual"))
    db.commit()
    return job


def cancel_scheduled(db: Session, user: User, post: Post) -> Post:
    """Cancel jobs that haven't started yet; the post returns to `approved`."""
    from app.models import PostStatus

    jobs = [j for j in post.jobs if j.status in (JobStatus.SCHEDULED, JobStatus.QUEUED)]
    if not jobs:
        raise Conflict("NOTHING_TO_CANCEL", "There are no pending jobs to cancel")
    for j in jobs:
        db.delete(j)
    db.flush()
    db.refresh(post)
    if post.jobs:
        runner.refresh_post_status(db, post)
    else:
        post.status = PostStatus.APPROVED
        post.scheduled_at = None
    db.add(
        ApprovalEvent(
            post_id=post.id,
            version=post.version,
            action=ApprovalAction.EDITED,
            actor_id=user.id,
            comment="Schedule cancelled",
        )
    )
    db.commit()
    return post
