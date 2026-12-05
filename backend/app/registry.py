"""Holds the active model in memory, applies the moderation policy, and runs
retraining with a promotion gate."""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .ml.dataset import Example, Splits, clean_text, load, stratified_split
from .ml.model import Prediction, ToxicityModel
from .ml.train import train_and_evaluate
from .models import AuditLog, Decision, ModelVersion, utcnow

log = logging.getLogger("moddesk.registry")

_lock = threading.RLock()
_active: ToxicityModel | None = None
_training = threading.Event()


@dataclass
class Verdict:
    action: str  # publish | review | auto_remove
    prediction: Prediction
    priority: float


def decide(model: ToxicityModel, pred: Prediction) -> Verdict:
    """Map model scores to an action using the model's tuned thresholds.
    Queue priority puts likely hate speech first, then by harm score."""
    t = model.thresholds
    if pred.harm >= t["auto_remove"]:
        action = "auto_remove"
    elif pred.harm >= t["review"]:
        action = "review"
    else:
        action = "publish"
    priority = round(pred.harm + pred.probabilities["hate"], 4)
    return Verdict(action, pred, priority)


def active_model() -> ToxicityModel:
    if _active is None:
        raise RuntimeError("No active model. Run: python -m scripts.train_initial")
    return _active


def set_active(model: ToxicityModel) -> None:
    global _active
    with _lock:
        _active = model


def load_active(db: Session) -> ToxicityModel | None:
    """On startup: load the version marked active in the database, or register
    the newest model found on disk."""
    row = db.scalar(select(ModelVersion).where(ModelVersion.status == "active"))
    if row is None:
        on_disk = sorted(p for p in settings.models_dir.glob("*") if (p / "meta.json").exists())
        if not on_disk:
            return None
        model = ToxicityModel.load(on_disk[-1])
        db.add(ModelVersion(version=model.version, status="active", metrics=model.metrics,
                            thresholds=model.thresholds, activated_at=utcnow(),
                            note="Initial model trained by scripts/train_initial.py"))
        db.add(AuditLog(actor="system", action="model_registered", detail={"version": model.version}))
        db.commit()
    else:
        model = ToxicityModel.load(settings.models_dir / row.version)
    set_active(model)
    return model


@lru_cache(maxsize=1)
def base_splits() -> Splits:
    return stratified_split(load(settings.dataset_path))


def moderator_examples(db: Session, exclude: set[str]) -> list[Example]:
    """Latest moderator label per post, skipping any text that also appears in
    the validation/test sets (so evaluation stays honest)."""
    latest: dict[int, Decision] = {}
    for d in db.scalars(select(Decision).order_by(Decision.id)):
        latest[d.post_id] = d
    out = []
    for d in latest.values():
        if clean_text(d.post.text).lower() not in exclude:
            out.append(Example(d.post.text, d.label))
    return out


def is_training() -> bool:
    return _training.is_set()


def start_retrain(requested_by: str) -> str | None:
    """Kick off retraining in a background thread. Returns the new version id,
    or None if a run is already in progress."""
    with _lock:
        if _training.is_set():
            return None
        _training.set()
    version = datetime.now(timezone.utc).strftime("v%Y%m%d-%H%M%S")
    with SessionLocal() as db:
        db.add(ModelVersion(version=version, status="training", note=f"Requested by {requested_by}"))
        db.add(AuditLog(actor=requested_by, action="retrain_started", detail={"version": version}))
        db.commit()
    threading.Thread(target=_retrain, args=(version, requested_by), daemon=True).start()
    return version


# The candidate must not be worse than the active model on the fixed test set.
PROMOTION_RULES = {"macro_f1_drop": 0.005, "harmful_recall_drop": 0.01}


def promotion_check(candidate: dict, current: dict) -> tuple[bool, str]:
    if not current:
        return True, "no active model"
    f1_new, f1_old = candidate.get("macro_f1", 0), current.get("macro_f1", 0)
    rec_new = candidate.get("policy", {}).get("harmful_recall", 0)
    rec_old = current.get("policy", {}).get("harmful_recall", 0)
    if f1_new < f1_old - PROMOTION_RULES["macro_f1_drop"]:
        return False, f"macro-F1 fell from {f1_old:.4f} to {f1_new:.4f}"
    if rec_new < rec_old - PROMOTION_RULES["harmful_recall_drop"]:
        return False, f"harmful recall fell from {rec_old:.4f} to {rec_new:.4f}"
    return True, f"macro-F1 {f1_old:.4f} to {f1_new:.4f}, recall {rec_old:.4f} to {rec_new:.4f}"


def _retrain(version: str, requested_by: str) -> None:
    try:
        splits = base_splits()
        exclude = {clean_text(e.text).lower() for e in splits.val + splits.test}
        with SessionLocal() as db:
            extra = moderator_examples(db, exclude)
        model = train_and_evaluate(splits, extra_train=extra, version=version)
        model.save(settings.models_dir / version)
        with SessionLocal() as db:
            row = db.scalar(select(ModelVersion).where(ModelVersion.version == version))
            current = db.scalar(select(ModelVersion).where(ModelVersion.status == "active"))
            ok, reason = promotion_check(model.metrics, current.metrics if current else {})
            row.metrics, row.thresholds = model.metrics, model.thresholds
            if ok:
                if current:
                    current.status = "retired"
                row.status, row.activated_at = "active", utcnow()
                set_active(model)
            else:
                row.status = "rejected"
            row.note = f"{'Promoted' if ok else 'Rejected'}: {reason}. Trained with {len(extra)} moderator labels."
            db.add(AuditLog(actor="system", action="model_promoted" if ok else "model_rejected",
                            detail={"version": version, "reason": reason, "extra_labels": len(extra)}))
            db.commit()
    except Exception as exc:  # keep the service up; record the failure
        log.exception("retrain failed")
        with SessionLocal() as db:
            row = db.scalar(select(ModelVersion).where(ModelVersion.version == version))
            if row:
                row.status, row.note = "failed", f"Failed: {exc}"[:500]
            db.commit()
    finally:
        _training.clear()


def activate(db: Session, version: str, actor: str) -> ModelVersion:
    """Manual promotion or rollback to an existing version."""
    row = db.scalar(select(ModelVersion).where(ModelVersion.version == version))
    if row is None or row.status not in ("retired", "rejected", "candidate", "active"):
        raise ValueError("version cannot be activated")
    model = ToxicityModel.load(settings.models_dir / version)
    for other in db.scalars(select(ModelVersion).where(ModelVersion.status == "active")):
        other.status = "retired"
    row.status, row.activated_at = "active", utcnow()
    db.add(AuditLog(actor=actor, action="model_activated", detail={"version": version}))
    db.commit()
    set_active(model)
    return row
