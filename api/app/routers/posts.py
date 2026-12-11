import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Business, Post, PostStatus
from app.schemas import Page, PostDetailOut, PostOut
from app.services.access import get_post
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
