"""Shared logic for ingesting posts and shaping responses."""
from sqlalchemy.orm import Session

from . import registry
from .models import AuditLog, Post, ReviewItem
from .schemas import DecisionOut, PostDetail, PostOut

STATUS_FOR_ACTION = {"publish": "published", "review": "in_review", "auto_remove": "auto_removed"}


def ingest(db: Session, author: str, text: str) -> tuple[Post, registry.Verdict]:
    model = registry.active_model()
    verdict = registry.decide(model, model.predict(text))
    p = verdict.prediction.probabilities
    post = Post(author=author, text=text, status=STATUS_FOR_ACTION[verdict.action],
                predicted_label=verdict.prediction.label, harm_score=round(verdict.prediction.harm, 4),
                p_clean=round(p["clean"], 4), p_offensive=round(p["offensive"], 4),
                p_hate=round(p["hate"], 4), model_version=model.version)
    db.add(post)
    db.flush()
    if verdict.action == "review":
        db.add(ReviewItem(post_id=post.id, priority=verdict.priority))
    if verdict.action == "auto_remove":
        db.add(AuditLog(actor="model", action="auto_removed", post_id=post.id,
                        detail={"harm": post.harm_score, "version": model.version}))
    db.commit()
    return post, verdict


def to_out(p: Post) -> PostOut:
    return PostOut(id=p.id, author=p.author, text=p.text, status=p.status,
                   predicted_label=p.predicted_label, harm_score=p.harm_score,
                   probabilities={"clean": p.p_clean, "offensive": p.p_offensive, "hate": p.p_hate},
                   model_version=p.model_version, created_at=p.created_at)


def to_detail(p: Post) -> PostDetail:
    return PostDetail(
        **to_out(p).model_dump(),
        explanation=registry.active_model().explain(p.text),
        review_state=p.review.state if p.review else None,
        decisions=[DecisionOut(id=d.id, moderator=d.moderator.username, action=d.action, label=d.label,
                               note=d.note, model_label=d.model_label, created_at=d.created_at)
                   for d in p.decisions],
    )
