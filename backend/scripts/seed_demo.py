"""Fill a fresh database with a week of realistic demo activity, so the
dashboard has history the first time you open it.

Posts come from the held-back 'traffic' split and go through the real
ingestion path (model + policy). Only their timestamps are back-dated.
Older review items are then decided by the demo moderators using the
dataset's human labels, and a few wrongly auto-removed posts are restored
"on appeal".

usage: python -m scripts.seed_demo [--posts 1500] [--days 7]
"""
import argparse
import random
from datetime import timedelta

from sqlalchemy import select

from app import registry
from app.db import Base, SessionLocal, engine
from app.ml.dataset import clean_text
from app.models import AuditLog, Decision, Post, ReviewItem, User, utcnow
from app.services import ingest
from scripts.create_users import main as create_users
from scripts.simulate_traffic import HANDLES, as_post


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--posts", type=int, default=1500)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--clean-share", type=float, default=0.8)
    args = ap.parse_args()

    Base.metadata.create_all(engine)
    create_users()
    rng = random.Random(11)
    pool = registry.base_splits().traffic
    clean = [e for e in pool if e.label == "clean"]
    harmful = [e for e in pool if e.label != "clean"]
    truth: dict[str, str] = {}
    now = utcnow()

    with SessionLocal() as db:
        if registry.load_active(db) is None:
            raise SystemExit("Train a model first: python -m scripts.train_initial")
        mods = db.scalars(select(User).where(User.role == "moderator")).all()

        # Busier in the evening, quieter overnight (simple daily cycle).
        def random_time():
            while True:
                t = now - timedelta(seconds=rng.uniform(0, args.days * 86400))
                if rng.random() < 0.35 + 0.65 * (t.hour >= 12):
                    return t

        times = sorted(random_time() for _ in range(args.posts))
        for t in times:
            ex = rng.choice(clean if rng.random() < args.clean_share else harmful)
            text = as_post(ex.text)
            post, _ = ingest(db, rng.choice(HANDLES), text)
            truth[clean_text(text)] = ex.label
            post.created_at = t
            if post.review:
                post.review.enqueued_at = t
            for a in db.scalars(select(AuditLog).where(AuditLog.post_id == post.id)):
                a.created_at = t
        db.commit()

        def rule(post: Post, label: str, at, note=""):
            action = "approve" if label == "clean" or (label == "offensive" and rng.random() < 0.3) else "remove"
            mod = rng.choice(mods)
            before = post.status
            post.status = "published" if action == "approve" else "removed"
            db.add(Decision(post_id=post.id, moderator_id=mod.id, action=action, label=label, note=note,
                            model_label=post.predicted_label, previous_status=before, created_at=at))
            db.add(AuditLog(actor=mod.username, action=f"post_{action}d", post_id=post.id, created_at=at,
                            detail={"label": label, "from": before, "to": post.status, "note": note}))

        # Moderators have cleared everything older than 12 hours, 4 to 45 minutes after it arrived.
        for item in db.scalars(select(ReviewItem).where(ReviewItem.state == "pending")):
            if item.enqueued_at < now - timedelta(hours=12):
                done = min(item.enqueued_at + timedelta(minutes=rng.uniform(4, 45)), now)
                item.state, item.done_at = "done", done
                rule(item.post, truth.get(clean_text(item.post.text), item.post.predicted_label), done)

        # Appeals: some auto-removed posts that people label clean get restored.
        for post in db.scalars(select(Post).where(Post.status == "auto_removed")):
            if truth.get(clean_text(post.text)) == "clean" and rng.random() < 0.7:
                rule(post, "clean", post.created_at + timedelta(hours=rng.uniform(1, 20)),
                     note="appeal: not abusive in context")
        db.commit()
        counts = {s: db.query(Post).filter(Post.status == s).count()
                  for s in ("published", "in_review", "removed", "auto_removed")}
    print(counts)


if __name__ == "__main__":
    main()
