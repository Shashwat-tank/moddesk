from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import registry
from ..auth import current_user
from ..db import get_db
from ..models import Decision, Post, User
from ..schemas import PostDetail, PostIn, PostPage, Scores, TextIn
from ..services import ingest, to_detail, to_out

router = APIRouter(prefix="/api", tags=["posts"])


@router.post("/posts", status_code=201)
def submit_post(body: PostIn, db: Session = Depends(get_db)):
    """Ingestion endpoint the host platform calls for every new post.
    (In production this would sit behind service-to-service auth.)"""
    post, verdict = ingest(db, body.author, body.text)
    return {"id": post.id, "status": post.status, "action": verdict.action,
            "harm": post.harm_score, "model_version": post.model_version}


@router.post("/classify", response_model=Scores)
def classify(body: TextIn, _: User = Depends(current_user)):
    """Playground: score text without storing it."""
    model = registry.active_model()
    verdict = registry.decide(model, model.predict(body.text))
    return Scores(label=verdict.prediction.label, harm=round(verdict.prediction.harm, 4),
                  probabilities={k: round(v, 4) for k, v in verdict.prediction.probabilities.items()},
                  action=verdict.action, model_version=model.version,
                  explanation=model.explain(body.text))


@router.get("/posts", response_model=PostPage)
def list_posts(
    status: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Post)
    if status:
        stmt = stmt.where(Post.status == status)
    if q:
        stmt = stmt.where(Post.text.ilike(f"%{q}%") | Post.author.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Post.id.desc()).limit(limit).offset(offset))
    return PostPage(total=total, items=[to_out(p) for p in rows])


@router.get("/posts/{post_id}", response_model=PostDetail)
def get_post(post_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    post = db.scalar(select(Post).where(Post.id == post_id).options(
        selectinload(Post.decisions).selectinload(Decision.moderator), selectinload(Post.review)))
    if post is None:
        raise HTTPException(404, "Post not found")
    return to_detail(post)
