"""API request/response models."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Label = Literal["clean", "offensive", "hate"]


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=8, max_length=200)


class Me(BaseModel):
    username: str
    role: str
    token: str | None = None


class PostIn(BaseModel):
    author: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=5000)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class Scores(BaseModel):
    label: str
    harm: float
    probabilities: dict[str, float]
    action: str
    model_version: str
    explanation: list[dict]


class PostOut(BaseModel):
    id: int
    author: str
    text: str
    status: str
    predicted_label: str
    harm_score: float
    probabilities: dict[str, float]
    model_version: str
    created_at: datetime


class DecisionOut(BaseModel):
    id: int
    moderator: str
    action: str
    label: str
    note: str
    model_label: str
    created_at: datetime


class PostDetail(PostOut):
    explanation: list[dict]
    decisions: list[DecisionOut]
    review_state: str | None


class PostPage(BaseModel):
    total: int
    items: list[PostOut]


class QueueItem(BaseModel):
    item_id: int
    priority: float
    enqueued_at: datetime
    claimed_until: datetime
    post: PostDetail


class DecisionIn(BaseModel):
    action: Literal["approve", "remove"]
    label: Label
    note: str = Field(default="", max_length=500)


class ModelVersionOut(BaseModel):
    version: str
    status: str
    metrics: dict
    thresholds: dict
    note: str
    created_at: datetime
    activated_at: datetime | None
