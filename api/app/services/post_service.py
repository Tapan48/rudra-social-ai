"""Content lifecycle: generate, regenerate and edit posts (each change = new version)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai import graph as ai
from app.ai.claim_validator import validate_claims
from app.errors import Conflict, Unprocessable
from app.models import (
    ApprovalAction,
    ApprovalEvent,
    Business,
    Post,
    PostStatus,
    PostVersion,
    User,
    VersionSource,
)
from app.schemas import PostEditIn, _norm_hashtags, _validate_platform_content
from app.services.formatting import build_variants

# Content can only change while nothing has been handed to the publisher.
EDITABLE_STATUSES = {PostStatus.DRAFT, PostStatus.PENDING_APPROVAL, PostStatus.APPROVED, PostStatus.REJECTED}


def _brief(business: Business, post: Post) -> ai.Brief:
    return ai.Brief(
        business_name=business.name,
        industry=business.industry,
        description=business.description,
        verified_facts=list(business.verified_facts or []),
        location=business.location,
        topic=post.topic,
        audience=post.audience,
        tone=str(post.tone),
        platforms=list(post.platforms),
        extra_instructions=post.extra_instructions,
    )


def _apply_content(
    db: Session,
    post: Post,
    *,
    title: str,
    caption: str,
    hashtags: list[str],
    cta: str,
    flags: list[dict],
    source: VersionSource,
    user: User,
    instruction: str | None = None,
    image_prompt: str | None = None,
    bump_version: bool = True,
) -> None:
    hashtags = _norm_hashtags(hashtags)
    try:
        _validate_platform_content(caption + "\n" + cta, hashtags, list(post.platforms))
    except ValueError as exc:
        raise Unprocessable("PLATFORM_LIMIT", str(exc)) from exc
    if bump_version:
        post.version += 1
    post.title = title
    post.caption = caption
    post.hashtags = hashtags
    post.cta = cta
    post.claim_flags = flags
    post.platform_variants = build_variants(list(post.platforms), caption, cta, hashtags)
    if image_prompt is not None:
        post.image_prompt = image_prompt
    # Any content change invalidates a previous approval.
    post.status = PostStatus.DRAFT
    post.approved_version = None
    db.add(
        PostVersion(
            post_id=post.id,
            version=post.version,
            title=title,
            caption=caption,
            hashtags=hashtags,
            cta=cta,
            platform_variants=post.platform_variants,
            claim_flags=flags,
            source=source,
            instruction=instruction,
            created_by=user.id,
        )
    )


def generate_post(db: Session, user: User, business: Business, data) -> Post:
    post = Post(
        business_id=business.id,
        created_by=user.id,
        topic=data.topic,
        audience=data.audience,
        tone=data.tone,
        platforms=[str(p) for p in data.platforms],
        extra_instructions=data.extra_instructions,
        version=0,
    )
    result = ai.generate_content(_brief(business, post))
    db.add(post)
    db.flush()
    c = result.content
    _apply_content(
        db,
        post,
        title=c.title,
        caption=c.caption,
        hashtags=c.hashtags,
        cta=c.cta,
        flags=result.flags,
        source=VersionSource.AI_GENERATED,
        user=user,
        image_prompt=c.image_prompt,
    )
    db.commit()
    db.refresh(post)
    return post


def _ensure_editable(post: Post) -> None:
    if post.status not in EDITABLE_STATUSES:
        raise Conflict(
            "POST_LOCKED",
            f"Post is '{post.status}' and can no longer be changed. Duplicate it to create a new post.",
        )


def regenerate_post(db: Session, user: User, post: Post, instruction: str | None) -> Post:
    _ensure_editable(post)
    previous = ai.GeneratedContent(
        title=post.title,
        caption=post.caption,
        hashtags=post.hashtags,
        cta=post.cta,
        image_prompt=post.image_prompt or "",
    )
    result = ai.generate_content(
        _brief(post.business, post), instruction=instruction, previous=previous if instruction else None
    )
    c = result.content
    _apply_content(
        db,
        post,
        title=c.title,
        caption=c.caption,
        hashtags=c.hashtags,
        cta=c.cta,
        flags=result.flags,
        source=VersionSource.AI_REGENERATED,
        user=user,
        instruction=instruction,
        image_prompt=c.image_prompt,
    )
    db.add(
        ApprovalEvent(
            post_id=post.id,
            version=post.version,
            action=ApprovalAction.REGENERATED,
            actor_id=user.id,
            comment=instruction,
        )
    )
    db.commit()
    db.refresh(post)
    return post


def edit_post(db: Session, user: User, post: Post, data: PostEditIn) -> Post:
    _ensure_editable(post)
    if data.platforms:
        post.platforms = [str(p) for p in dict.fromkeys(data.platforms)]
    text = f"{data.caption}\n{data.cta}\n{' '.join(data.hashtags)}"
    flags = validate_claims(text, list(post.business.verified_facts or []))
    _apply_content(
        db,
        post,
        title=data.title if data.title is not None else post.title,
        caption=data.caption.strip(),
        hashtags=data.hashtags,
        cta=data.cta.strip(),
        flags=flags,
        source=VersionSource.USER_EDIT,
        user=user,
    )
    db.add(
        ApprovalEvent(post_id=post.id, version=post.version, action=ApprovalAction.EDITED, actor_id=user.id)
    )
    db.commit()
    db.refresh(post)
    return post
