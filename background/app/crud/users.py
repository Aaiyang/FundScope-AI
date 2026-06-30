from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Portfolio, User, WatchlistGroup
from ..schemas import RegisterRequest
from ..security import hash_password


def get_by_username_or_email(db: Session, value: str) -> User | None:
    return db.scalar(select(User).where(or_(User.username == value, User.email == value)))


def get_duplicate(db: Session, username: str, email: str) -> User | None:
    return db.scalar(select(User).where(or_(User.username == username, User.email == email)))


def create_user_with_defaults(db: Session, payload: RegisterRequest) -> User:
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        risk_preference=payload.risk_preference,
    )
    db.add(user)
    db.flush()
    db.add(Portfolio(user_id=user.id, name="我的基金组合"))
    db.add(WatchlistGroup(user_id=user.id, name="重点关注", sort_order=0))
    db.commit()
    db.refresh(user)
    return user
