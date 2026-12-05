"""The human review queue.

Several moderators work the queue at once, so claiming must be safe under
concurrency. We use optimistic locking: pick the best candidate, then claim it
with a conditional UPDATE that only succeeds if nobody else claimed it first.
If the UPDATE touches 0 rows we lost the race and try the next candidate.
This works the same on SQLite and PostgreSQL and needs no long-held locks.
"""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from ..auth import current_user
from ..config import settings
from ..db import get_db
from ..models import AuditLog, Decision, Post, ReviewItem, User, utcnow
from ..schemas import DecisionIn, QueueItem
from ..services import to_detail

router = APIRouter(prefix="/api", tags=["queue"])


def _claimable(now):
    expired = now - timedelta(seconds=settings.claim_timeout_seconds)
    return or_(ReviewItem.state == "pending",
               and_(ReviewItem.state == "claimed", ReviewItem.claimed_at < expired))


def _queue_item(db: Session, item: ReviewItem) -> QueueItem:
    post = db.scalar(select(Post).where(Post.id == item.post_id).options(
        selectinload(Post.decisions).selectinload(Decision.moderator), selectinload(Post.review)))
    return QueueItem(item_id=item.id, priority=item.priority, enqueued_at=item.enqueued_at,
                     claimed_until=item.claimed_at + timedelta(seconds=settings.claim_timeout_seconds),
                     post=to_detail(post))


class NextIn(BaseModel):
    skip: list[int] = Field(default_factory=list, max_length=500)  # items this moderator passed on


@router.post("/queue/next", response_model=QueueItem | None)
def claim_next(body: NextIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Claim the highest-priority item. Returns the item you already hold, if any."""
    skip = body.skip if body else []
    now = utcnow()
    held = db.scalar(select(ReviewItem).where(
        ReviewItem.state == "claimed", ReviewItem.claimed_by == user.id,
        ReviewItem.claimed_at >= now - timedelta(seconds=settings.claim_timeout_seconds)))
    if held:
        return _queue_item(db, held)
    for _ in range(5):  # a few retries if other moderators win the race
        candidate_id = db.scalar(
            select(ReviewItem.id).where(_claimable(now), ReviewItem.id.notin_(skip))
            .order_by(ReviewItem.priority.desc(), ReviewItem.enqueued_at).limit(1))
        if candidate_id is None:
            return None
        result = db.execute(
            update(ReviewItem)
            .where(ReviewItem.id == candidate_id, _claimable(now))
            .values(state="claimed", claimed_by=user.id, claimed_at=now))
        db.commit()
        if result.rowcount == 1:
            return _queue_item(db, db.get(ReviewItem, candidate_id))
    raise HTTPException(409, "Queue is busy, try again")


@router.post("/queue/{item_id}/release")
def release(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Skip: hand the item back to the queue for someone else."""
    result = db.execute(update(ReviewItem).where(
        ReviewItem.id == item_id, ReviewItem.state == "claimed", ReviewItem.claimed_by == user.id
    ).values(state="pending", claimed_by=None, claimed_at=None))
    db.commit()
    if result.rowcount != 1:
        raise HTTPException(409, "You don't hold this item")
    return {"ok": True}


def record_decision(db: Session, post: Post, user: User, body: DecisionIn) -> Decision:
    # Offensive content may be allowed (e.g. casual profanity) or removed;
    # approving hate speech or removing clean content is contradictory.
    if (body.action, body.label) in {("approve", "hate"), ("remove", "clean")}:
        raise HTTPException(422, "Action and label disagree")
    before = post.status
    post.status = "published" if body.action == "approve" else "removed"
    d = Decision(post_id=post.id, moderator_id=user.id, action=body.action, label=body.label,
                 note=body.note, model_label=post.predicted_label, previous_status=before)
    db.add(d)
    if post.review and post.review.state != "done":
        post.review.state, post.review.done_at = "done", utcnow()
    db.add(AuditLog(actor=user.username, action=f"post_{body.action}d", post_id=post.id,
                    detail={"label": body.label, "from": before, "to": post.status, "note": body.note}))
    db.commit()
    return d


@router.post("/queue/{item_id}/decide")
def decide_item(item_id: int, body: DecisionIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    item = db.get(ReviewItem, item_id)
    if item is None or item.state != "claimed" or item.claimed_by != user.id:
        raise HTTPException(409, "Claim this item before deciding (your claim may have expired)")
    d = record_decision(db, item.post, user, body)
    return {"decision_id": d.id, "status": item.post.status}


@router.post("/posts/{post_id}/decide")
def decide_post(post_id: int, body: DecisionIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Rule on any post directly, e.g. restore an auto-removed post after an appeal."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(404, "Post not found")
    if post.review and post.review.state == "claimed" and post.review.claimed_by != user.id:
        raise HTTPException(409, "Another moderator is reviewing this post")
    d = record_decision(db, post, user, body)
    return {"decision_id": d.id, "status": post.status}


@router.get("/queue/stats")
def queue_stats(_: User = Depends(current_user), db: Session = Depends(get_db)):
    now = utcnow()
    counts = dict(db.execute(select(ReviewItem.state, func.count()).group_by(ReviewItem.state)).all())
    oldest = db.scalar(select(func.min(ReviewItem.enqueued_at)).where(ReviewItem.state != "done"))
    return {"pending": counts.get("pending", 0), "claimed": counts.get("claimed", 0),
            "done": counts.get("done", 0),
            "oldest_waiting_seconds": int((now - oldest).total_seconds()) if oldest else 0}
