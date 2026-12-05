"""Create staff accounts. usage: python -m scripts.create_users
Creates admin / moderator demo users unless they exist. Passwords come from
MODDESK_ADMIN_PASSWORD and MODDESK_MOD_PASSWORD (defaults are for local demos only)."""
import os

from sqlalchemy import select

from app.auth import hash_password
from app.db import Base, SessionLocal, engine
from app.models import User

USERS = [
    ("admin", os.getenv("MODDESK_ADMIN_PASSWORD", "admin-demo-pass"), "admin"),
    ("maya", os.getenv("MODDESK_MOD_PASSWORD", "moderator-demo-pass"), "moderator"),
    ("leo", os.getenv("MODDESK_MOD_PASSWORD", "moderator-demo-pass"), "moderator"),
]


def main() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for name, pw, role in USERS:
            if not db.scalar(select(User).where(User.username == name)):
                db.add(User(username=name, password_hash=hash_password(pw), role=role))
                print(f"created {role} '{name}'")
        db.commit()


if __name__ == "__main__":
    main()
