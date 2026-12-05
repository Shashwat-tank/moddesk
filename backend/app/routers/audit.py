from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def audit_log(limit: int = Query(default=50, ge=1, le=200), before_id: int | None = None,
              post_id: int | None = None, _: User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Newest first, with keyset pagination (pass the last id as before_id)."""
    stmt = select(AuditLog)
    if before_id:
        stmt = stmt.where(AuditLog.id < before_id)
    if post_id:
        stmt = stmt.where(AuditLog.post_id == post_id)
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit)).all()
    return [{"id": r.id, "actor": r.actor, "action": r.action, "post_id": r.post_id,
             "detail": r.detail, "created_at": r.created_at} for r in rows]
