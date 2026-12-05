from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import registry
from ..auth import admin_user, current_user
from ..db import get_db
from ..models import Decision, ModelVersion, User
from ..schemas import ModelVersionOut

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("", response_model=list[ModelVersionOut])
def list_models(_: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc()))
    return [ModelVersionOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/status")
def training_status(_: User = Depends(current_user), db: Session = Depends(get_db)):
    labels = db.scalar(select(func.count(func.distinct(Decision.post_id))))
    model = registry.active_model()
    return {"training": registry.is_training(), "moderator_labels": labels,
            "active_version": model.version, "thresholds": model.thresholds}


@router.post("/retrain", status_code=202)
def retrain(user: User = Depends(admin_user)):
    version = registry.start_retrain(user.username)
    if version is None:
        raise HTTPException(409, "A training run is already in progress")
    return {"version": version, "status": "training"}


@router.post("/{version}/activate", response_model=ModelVersionOut)
def activate(version: str, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    try:
        row = registry.activate(db, version, user.username)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc))
    return ModelVersionOut.model_validate(row, from_attributes=True)
