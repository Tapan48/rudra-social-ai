"""Model → response helpers that add derived fields."""

from app.models import Post, PublishJob
from app.schemas import ApprovalEventOut, JobDetailOut, PostDetailOut, PostOut


def post_out(post: Post) -> PostOut:
    out = PostOut.model_validate(post)
    out.business_name = post.business.name if post.business else None
    return out


def post_detail_out(post: Post) -> PostDetailOut:
    out = PostDetailOut.model_validate(post)
    out.business_name = post.business.name if post.business else None
    out.approval_events = [
        ApprovalEventOut.model_validate(e).model_copy(
            update={"actor_name": e.actor.name if e.actor else None}
        )
        for e in post.approval_events
    ]
    return out


def job_detail_out(job: PublishJob) -> JobDetailOut:
    out = JobDetailOut.model_validate(job)
    out.post_title = (job.post.title or job.post.topic) if job.post else None
    return out
