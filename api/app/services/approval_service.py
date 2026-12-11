"""Approval state machine.

    draft ──submit──▶ pending_approval ──approve──▶ approved ──publish──▶ scheduled/publishing…
      ▲  ╲                 │  ╲                        │
      │   ╲──approve/reject─┼───╲──reject──▶ rejected   │
      └────── edit / regenerate (new version, approval reset) ◀──┘

Rules
- Approval is pinned to a *version* (`approved_version`). Any content change
  bumps the version and resets status to draft, so stale approvals can't publish.
- Content with unresolved HIGH-severity claim flags cannot be approved.
- Every transition is written to `approval_events` (who, when, which version, comment).
"""

from sqlalchemy.orm import Session

from app.ai.claim_validator import has_blocking_flags
from app.errors import Conflict
from app.models import ApprovalAction, ApprovalEvent, Post, PostStatus, User

SUBMITTABLE = {PostStatus.DRAFT, PostStatus.REJECTED}
DECIDABLE = {PostStatus.DRAFT, PostStatus.PENDING_APPROVAL}


def _event(db: Session, post: Post, user: User, action: ApprovalAction, comment: str | None) -> None:
    db.add(
        ApprovalEvent(post_id=post.id, version=post.version, action=action, actor_id=user.id, comment=comment)
    )


def _require(post: Post, allowed: set[PostStatus], action: str) -> None:
    if post.status not in allowed:
        raise Conflict(
            "INVALID_TRANSITION",
            f"Cannot {action} a post that is '{post.status}'",
            {"status": str(post.status), "allowed_from": sorted(str(s) for s in allowed)},
        )


def submit(db: Session, user: User, post: Post, comment: str | None = None) -> Post:
    _require(post, SUBMITTABLE, "submit")
    post.status = PostStatus.PENDING_APPROVAL
    _event(db, post, user, ApprovalAction.SUBMITTED, comment)
    db.commit()
    return post


def approve(db: Session, user: User, post: Post, comment: str | None = None) -> Post:
    _require(post, DECIDABLE, "approve")
    if has_blocking_flags(post.claim_flags or []):
        raise Conflict(
            "UNSUPPORTED_CLAIMS",
            "This version contains high-severity unsupported claims. Edit or regenerate it before approving.",
            [f for f in post.claim_flags if f.get("severity") == "high"],
        )
    post.status = PostStatus.APPROVED
    post.approved_version = post.version
    _event(db, post, user, ApprovalAction.APPROVED, comment)
    db.commit()
    return post


def reject(db: Session, user: User, post: Post, comment: str) -> Post:
    _require(post, DECIDABLE, "reject")
    post.status = PostStatus.REJECTED
    post.approved_version = None
    _event(db, post, user, ApprovalAction.REJECTED, comment)
    db.commit()
    return post


# Statuses in which an approved version may still get *additional* platform jobs.
# (Duplicates for an already-queued platform are blocked by the idempotency key.)
POST_APPROVAL_STATUSES = {
    PostStatus.APPROVED,
    PostStatus.SCHEDULED,
    PostStatus.PUBLISHING,
    PostStatus.PUBLISHED,
    PostStatus.PARTIALLY_FAILED,
    PostStatus.FAILED,
}


def ensure_publishable(post: Post) -> None:
    """Guard used by the publisher: only an explicitly approved, unchanged version may publish."""
    if post.approved_version != post.version or post.status not in POST_APPROVAL_STATUSES:
        raise Conflict(
            "NOT_APPROVED",
            "Only approved posts can be published. Approve the current version first.",
            {"status": str(post.status), "version": post.version, "approved_version": post.approved_version},
        )
