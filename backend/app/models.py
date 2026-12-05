"""Relational schema."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    """Staff accounts. Roles: 'moderator' reviews content, 'admin' also manages models."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="moderator")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    user: Mapped[User] = relationship()


class Post(Base):
    """A piece of user content submitted by the platform for moderation.

    status: published | in_review | removed (by a moderator) | auto_removed (by the model)
    """
    __tablename__ = "posts"
    __table_args__ = (Index("ix_posts_status_created", "status", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    author: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    predicted_label: Mapped[str] = mapped_column(String(20))
    harm_score: Mapped[float] = mapped_column(Float)
    p_clean: Mapped[float] = mapped_column(Float)
    p_offensive: Mapped[float] = mapped_column(Float)
    p_hate: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    review: Mapped["ReviewItem | None"] = relationship(back_populates="post", uselist=False)
    decisions: Mapped[list["Decision"]] = relationship(back_populates="post", order_by="Decision.id")


class ReviewItem(Base):
    """A post waiting for (or claimed by) a moderator.

    state: pending | claimed | done. Higher priority is reviewed first.
    """
    __tablename__ = "review_items"
    __table_args__ = (Index("ix_review_state_priority", "state", "priority"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), unique=True)
    priority: Mapped[float] = mapped_column(Float)
    state: Mapped[str] = mapped_column(String(10), default="pending")
    claimed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    enqueued_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    post: Mapped[Post] = relationship(back_populates="review")


class Decision(Base):
    """A moderator's ruling. The label doubles as new training data."""
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    moderator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(10))  # approve | remove
    label: Mapped[str] = mapped_column(String(20))   # clean | offensive | hate
    note: Mapped[str] = mapped_column(String(500), default="")
    model_label: Mapped[str] = mapped_column(String(20))
    previous_status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    post: Mapped[Post] = relationship(back_populates="decisions")
    moderator: Mapped[User] = relationship()


class ModelVersion(Base):
    """Model registry. status: training | candidate | active | retired | rejected | failed"""
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    thresholds: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    """Append-only record of every action that changes content or models."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(40))  # username, or "model" / "system"
    action: Mapped[str] = mapped_column(String(40))
    post_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
