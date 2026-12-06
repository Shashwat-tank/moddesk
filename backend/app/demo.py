"""Demo mode: sample data and simulated live activity for a public deployment.

seed() fills an empty database with a week of realistic activity. Posts come
from the held-back 'traffic' split and go through the real ingestion path
(model + policy); only their timestamps are back-dated. Older review items are
decided by the demo moderators using the dataset's human labels, and a few
wrongly auto-removed posts are restored "on appeal".

start_live_traffic() keeps posting a new item every so often, so a visitor
always finds fresh posts in the queue.
"""
import html
import logging
import random
import re
import threading
from datetime import timedelta

from sqlalchemy import func, select

from . import registry
from .auth import hash_password
from .db import Base, SessionLocal, engine
from .ml.dataset import clean_text
from .models import AuditLog, Decision, Post, ReviewItem, User, utcnow
from .services import ingest

log = logging.getLogger("moddesk.demo")

DEMO_USERS = [("admin", "admin-demo-pass", "admin"),
              ("maya", "moderator-demo-pass", "moderator"),
              ("leo", "moderator-demo-pass", "moderator")]

_RT = re.compile(r'^\W*(RT\s+)?@\w+:\s*')


def as_post(tweet: str) -> str:
    """Make a dataset tweet read like a forum post: unescape HTML and drop
    leading retweet markers. The words the model sees are unchanged."""
    text = html.unescape(tweet)
    for _ in range(3):
        text = _RT.sub("", text)
    return text.strip(' "\u201c\u201d') or html.unescape(tweet)


HANDLES = ["river_k", "nova22", "j.bennett", "quietfox", "ash_m", "pixelpaul", "dee_codes",
           "marcus.t", "lin_y", "sam_rivers", "kai.o", "zoe_writes", "omar_h", "tess", "bigdan"]



def create_users(users=DEMO_USERS) -> None:
    with SessionLocal() as db:
        for name, pw, role in users:
            if not db.scalar(select(User).where(User.username == name)):
                db.add(User(username=name, password_hash=hash_password(pw), role=role))
        db.commit()


def seed(posts: int = 1500, days: int = 7, clean_share: float = 0.8) -> dict:
    """Back-dated demo activity. See module docstring."""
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
            raise RuntimeError("Train a model first: python -m scripts.train_initial")
        mods = db.scalars(select(User).where(User.role == "moderator")).all()

        # Busier in the evening, quieter overnight (simple daily cycle).
        def random_time():
            while True:
                t = now - timedelta(seconds=rng.uniform(0, days * 86400))
                if rng.random() < 0.35 + 0.65 * (t.hour >= 12):
                    return t

        times = sorted(random_time() for _ in range(posts))
        for t in times:
            ex = rng.choice(clean if rng.random() < clean_share else harmful)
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
    return counts



def is_empty() -> bool:
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(Post)) or 0) == 0


def start_live_traffic(every_seconds: float = 45, clean_share: float = 0.8) -> None:
    """Post one simulated item every `every_seconds` in a daemon thread."""
    def run():
        rng = random.Random()
        pool = registry.base_splits().traffic
        clean = [e for e in pool if e.label == "clean"]
        harmful = [e for e in pool if e.label != "clean"]
        stop = threading.Event()
        while not stop.wait(every_seconds):
            try:
                ex = rng.choice(clean if rng.random() < clean_share else harmful)
                with SessionLocal() as db:
                    ingest(db, rng.choice(HANDLES), as_post(ex.text))
            except Exception:
                log.exception("live traffic post failed")
    threading.Thread(target=run, daemon=True, name="demo-traffic").start()
