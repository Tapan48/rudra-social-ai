import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Business, JobStatus, Post, PublishJob
from app.schemas import JobDetailOut, Page
from app.services import publish_service
from app.services.access import get_job
from app.services.serializers import job_detail_out

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=Page[JobDetailOut])
def list_jobs(
    db: DbSession,
    user: CurrentUser,
    status: Annotated[list[JobStatus] | None, Query()] = None,
    platform: str | None = None,
    post_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[JobDetailOut]:
    stmt = select(PublishJob).join(Post).join(Business).where(Business.owner_id == user.id)
    if status:
        stmt = stmt.where(PublishJob.status.in_(status))
    if platform:
        stmt = stmt.where(PublishJob.platform == platform)
    if post_id:
        stmt = stmt.where(PublishJob.post_id == post_id)
    jobs = list(
        db.scalars(
            stmt.options(selectinload(PublishJob.attempt_logs), selectinload(PublishJob.post)).order_by(
                PublishJob.updated_at.desc()
            )
        )
    )
    start = (page - 1) * page_size
    return Page[JobDetailOut](
        items=[job_detail_out(j) for j in jobs[start : start + page_size]],
        total=len(jobs),
        page=page,
        page_size=page_size,
    )


@router.get("/{job_id}", response_model=JobDetailOut)
def get_one(job_id: uuid.UUID, db: DbSession, user: CurrentUser) -> JobDetailOut:
    return job_detail_out(get_job(db, user, job_id))


@router.post("/{job_id}/retry", response_model=JobDetailOut)
def retry(job_id: uuid.UUID, db: DbSession, user: CurrentUser) -> JobDetailOut:
    """Manually retry a failed job (same idempotency key ⇒ still can't double-post)."""
    return job_detail_out(publish_service.retry_job(db, get_job(db, user, job_id)))
