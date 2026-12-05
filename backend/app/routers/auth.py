from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user, issue_token, verify_password
from ..db import get_db
from ..models import User
from ..schemas import Credentials, Me

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Me)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return Me(username=user.username, role=user.role, token=issue_token(db, user))


@router.get("/me", response_model=Me)
def me(user: User = Depends(current_user)):
    return Me(username=user.username, role=user.role)
