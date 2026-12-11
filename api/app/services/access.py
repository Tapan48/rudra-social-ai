"""Ownership-scoped loaders: every lookup is restricted to the current user's data."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFound
from app.models import Business, Post, PublishJob, User


def get_business(db: Session, user: User, business_id: uuid.UUID) -> Business:
    biz = db.scalar(select(Business).where(Business.id == business_id, Business.owner_id == user.id))
    if biz is None:
        raise NotFound("Business")
    return biz


def get_post(db: Session, user: User, post_id: uuid.UUID, *, for_update: bool = False) -> Post:
    stmt = select(Post).join(Business).where(Post.id == post_id, Business.owner_id == user.id)
    if for_update:
        stmt = stmt.with_for_update(of=Post)
    post = db.scalar(stmt)
    if post is None:
        raise NotFound("Post")
    return post


def get_job(db: Session, user: User, job_id: uuid.UUID) -> PublishJob:
    job = db.scalar(
        select(PublishJob)
        .join(Post)
        .join(Business)
        .where(PublishJob.id == job_id, Business.owner_id == user.id)
    )
    if job is None:
        raise NotFound("Job")
    return job
