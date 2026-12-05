"""Dashboard metrics. Aggregation over a recent window is done in Python so the
same code runs on SQLite and PostgreSQL; at scale this would move to SQL views
or a warehouse."""
from collections import Counter
from datetime import timedelta
from statistics import median

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import registry
from ..auth import current_user
from ..db import get_db
from ..ml.dataset import LABELS
from ..models import Decision, Post, ReviewItem, User, utcnow

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/overview")
def overview(hours: int = Query(default=24, ge=1, le=24 * 30), _: User = Depends(current_user),
             db: Session = Depends(get_db)):
    now = utcnow()
    since = now - timedelta(hours=hours)

    by_status = dict(db.execute(select(Post.status, func.count()).group_by(Post.status)).all())

    # Hourly volume by outcome.
    buckets: dict[str, Counter] = {}
    for created, status in db.execute(select(Post.created_at, Post.status).where(Post.created_at >= since)):
        key = created.replace(minute=0, second=0, microsecond=0).isoformat()
        buckets.setdefault(key, Counter())[status] += 1
    volume = []
    for h in range(hours - 1, -1, -1):
        key = (now - timedelta(hours=h)).replace(minute=0, second=0, microsecond=0).isoformat()
        c = buckets.get(key, Counter())
        volume.append({"hour": key, "published": c["published"], "in_review": c["in_review"],
                       "removed": c["removed"], "auto_removed": c["auto_removed"]})

    # Model vs moderator: how often the human agreed with the model.
    decisions = db.scalars(select(Decision).where(Decision.created_at >= since)).all()
    matrix = [[0] * len(LABELS) for _ in LABELS]
    idx = {l: i for i, l in enumerate(LABELS)}
    for d in decisions:
        matrix[idx[d.model_label]][idx[d.label]] += 1
    agree_harmful = sum((d.model_label != "clean") == (d.label != "clean") for d in decisions)

    # Appeals: model auto-removals that a moderator later restored.
    restored = sum(d.action == "approve" and d.previous_status == "auto_removed" for d in decisions)
    auto_removed_in_window = db.scalar(select(func.count()).select_from(Post).where(
        Post.created_at >= since, Post.status.in_(["auto_removed"]))) or 0

    waits = [(r.done_at - r.enqueued_at).total_seconds() for r in db.scalars(
        select(ReviewItem).where(ReviewItem.state == "done", ReviewItem.done_at >= since))]

    model = registry.active_model()
    return {
        "window_hours": hours,
        "posts_by_status": {s: by_status.get(s, 0) for s in ("published", "in_review", "removed", "auto_removed")},
        "volume": volume,
        "decisions": len(decisions),
        "moderator_agreement": round(agree_harmful / len(decisions), 4) if decisions else None,
        "model_vs_moderator": {"labels": list(LABELS), "matrix": matrix,
                               "rows": "model label", "cols": "moderator label"},
        "appeals_restored": restored,
        "auto_removed_in_window": auto_removed_in_window,
        "median_review_seconds": round(median(waits)) if waits else None,
        "decisions_by_moderator": dict(Counter(d.moderator.username for d in decisions)),
        "active_model": {"version": model.version, "macro_f1": model.metrics.get("macro_f1"),
                         "thresholds": model.thresholds},
    }
