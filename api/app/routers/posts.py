import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi import status as http_status
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Business, Post, PostStatus
from app.schemas import (
    ApprovalIn,
    GenerateIn,
    Page,
    PostDetailOut,
    PostEditIn,
    PostOut,
    PublishIn,
    RegenerateIn,
    RejectIn,
    SimulateFailureIn,
)
from app.services import approval_service, post_service, publish_service
from app.services.access import get_business, get_post
from app.services.serializers import post_detail_out, post_out

router = APIRouter(prefix="/posts", tags=["posts"])


@router.get("", response_model=Page[PostOut])
def list_posts(
    db: DbSession,
    user: CurrentUser,
    status: Annotated[list[PostStatus] | None, Query()] = None,
    business_id: uuid.UUID | None = None,
    platform: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[PostOut]:
    stmt = select(Post).join(Business).where(Business.owner_id == user.id)
    if status:
        stmt = stmt.where(Post.status.in_(status))
    if business_id:
        stmt = stmt.where(Post.business_id == business_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Post.topic.ilike(like), Post.caption.ilike(like), Post.title.ilike(like)))
    posts = list(db.scalars(stmt.options(selectinload(Post.business)).order_by(Post.updated_at.desc())))
    if platform:  # JSON array filter done in Python to stay DB-agnostic
        posts = [p for p in posts if platform in p.platforms]
    total = len(posts)
    start = (page - 1) * page_size
    return Page[PostOut](
        items=[post_out(p) for p in posts[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{post_id}", response_model=PostDetailOut)
def get_post_detail(post_id: uuid.UUID, db: DbSession, user: CurrentUser) -> PostDetailOut:
    return post_detail_out(get_post(db, user, post_id))


@router.post("/generate", response_model=PostDetailOut, status_code=http_status.HTTP_201_CREATED)
def generate(body: GenerateIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Generate a new draft post with AI (caption, hashtags, CTA) and validate its claims."""
    business = get_business(db, user, body.business_id)
    return post_detail_out(post_service.generate_post(db, user, business, body))


@router.post("/{post_id}/regenerate", response_model=PostDetailOut)
def regenerate(post_id: uuid.UUID, body: RegenerateIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Regenerate content, optionally steering it with an instruction (e.g. "make it shorter")."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(post_service.regenerate_post(db, user, post, body.instruction))


@router.patch("/{post_id}", response_model=PostDetailOut)
def edit(post_id: uuid.UUID, body: PostEditIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Manually edit content. Creates a new version, re-validates claims and resets approval."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(post_service.edit_post(db, user, post, body))


@router.post("/{post_id}/submit", response_model=PostDetailOut)
def submit(post_id: uuid.UUID, body: ApprovalIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Send a draft for review."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(approval_service.submit(db, user, post, body.comment))


@router.post("/{post_id}/approve", response_model=PostDetailOut)
def approve(post_id: uuid.UUID, body: ApprovalIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Explicitly approve the *current version*. Required before any publishing."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(approval_service.approve(db, user, post, body.comment))


@router.post("/{post_id}/reject", response_model=PostDetailOut)
def reject(post_id: uuid.UUID, body: RejectIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Reject with a reason. The post can then be edited/regenerated and resubmitted."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(approval_service.reject(db, user, post, body.comment))


@router.post("/{post_id}/publish", response_model=PostDetailOut, status_code=http_status.HTTP_202_ACCEPTED)
def publish(post_id: uuid.UUID, body: PublishIn, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Publish now or schedule. Only approved posts; creates one idempotent background job per platform."""
    post = get_post(db, user, post_id, for_update=True)
    post, _ = publish_service.request_publish(db, user, post, body)
    db.refresh(post)
    return post_detail_out(post)


@router.post("/{post_id}/cancel-schedule", response_model=PostDetailOut)
def cancel_schedule(post_id: uuid.UUID, db: DbSession, user: CurrentUser) -> PostDetailOut:
    """Cancel jobs that have not started yet."""
    post = get_post(db, user, post_id, for_update=True)
    return post_detail_out(publish_service.cancel_scheduled(db, user, post))


@router.put("/{post_id}/simulate-failure", response_model=PostDetailOut)
def simulate_failure(
    post_id: uuid.UUID, body: SimulateFailureIn, db: DbSession, user: CurrentUser
) -> PostDetailOut:
    """Demo helper: make the MOCK provider fail for this post to showcase retries."""
    post = get_post(db, user, post_id, for_update=True)
    post.simulate_failure = body.enabled
    db.commit()
    return post_detail_out(post)
