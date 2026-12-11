from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.deps import CurrentUser, DbSession
from app.models import Business, JobStatus, Post, PostStatus, PublishJob
from app.schemas import DashboardOut
from app.services.serializers import job_detail_out, post_out

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardOut)
def stats(db: DbSession, user: CurrentUser) -> DashboardOut:
    owned_posts = select(Post.id).join(Business).where(Business.owner_id == user.id)

    post_counts = dict(
        db.execute(
            select(Post.status, func.count()).where(Post.id.in_(owned_posts)).group_by(Post.status)
        ).all()
    )
    job_counts = dict(
        db.execute(
            select(PublishJob.status, func.count())
            .where(PublishJob.post_id.in_(owned_posts))
            .group_by(PublishJob.status)
        ).all()
    )

    # 7-day publish trend (per day, per platform)
    today = datetime.now(UTC).date()
    since = datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=UTC)
    rows = db.execute(
        select(func.date(PublishJob.published_at), PublishJob.platform, func.count())
        .where(PublishJob.post_id.in_(owned_posts), PublishJob.published_at >= since)
        .group_by(func.date(PublishJob.published_at), PublishJob.platform)
    ).all()
    trend = {
        (today - timedelta(days=i)).isoformat(): {"facebook": 0, "instagram": 0} for i in range(6, -1, -1)
    }
    for day, platform, n in rows:
        key = day.isoformat() if hasattr(day, "isoformat") else str(day)
        if key in trend:
            trend[key][str(platform)] = n

    upcoming = db.scalars(
        select(Post)
        .where(Post.id.in_(owned_posts), Post.status == PostStatus.SCHEDULED)
        .order_by(Post.scheduled_at)
        .limit(5)
    ).all()
    recent_jobs = db.scalars(
        select(PublishJob)
        .where(PublishJob.post_id.in_(owned_posts))
        .order_by(PublishJob.updated_at.desc())
        .limit(8)
    ).all()
    awaiting = post_counts.get(PostStatus.DRAFT, 0) + post_counts.get(PostStatus.PENDING_APPROVAL, 0)

    return DashboardOut(
        totals={
            "total_posts": sum(post_counts.values()),
            "scheduled_posts": post_counts.get(PostStatus.SCHEDULED, 0),
            "published_posts": post_counts.get(PostStatus.PUBLISHED, 0),
            "failed_jobs": job_counts.get(JobStatus.FAILED, 0),
            "awaiting_approval": awaiting,
            "total_jobs": sum(job_counts.values()),
        },
        posts_by_status={str(s): post_counts.get(s, 0) for s in PostStatus},
        jobs_by_status={str(s): job_counts.get(s, 0) for s in JobStatus},
        publish_trend=[{"date": d, **v} for d, v in trend.items()],
        upcoming=[post_out(p) for p in upcoming],
        recent_jobs=[job_detail_out(j) for j in recent_jobs],
    )
