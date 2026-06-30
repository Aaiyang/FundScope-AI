from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db
from ..models import User, UserNotification
from ..models.common import utcnow


router = APIRouter(prefix="/notifications", tags=["notifications"])


def _metadata(value: str) -> dict:
    try:
        data = json.loads(value or "{}")
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _to_dict(item: UserNotification) -> dict:
    return {
        "id": item.id,
        "notification_type": item.notification_type,
        "severity": item.severity,
        "title": item.title,
        "content": item.content,
        "related_fund_code": item.related_fund_code,
        "related_fund_name": item.related_fund_name,
        "related_url": item.related_url,
        "source": item.source,
        "metadata": _metadata(item.metadata_json),
        "is_read": item.is_read,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "read_at": item.read_at.isoformat() if item.read_at else None,
    }


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    notification_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    statement = (
        select(UserNotification)
        .where(UserNotification.user_id == current_user.id)
        .order_by(UserNotification.created_at.desc())
    )
    if unread_only:
        statement = statement.where(UserNotification.is_read.is_(False))
    if notification_type:
        statement = statement.where(UserNotification.notification_type == notification_type)
    items = list(db.scalars(statement.limit(limit)))
    return [_to_dict(item) for item in items]


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(UserNotification, notification_id)
    if item is None or item.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="提醒不存在")
    item.is_read = True
    item.read_at = utcnow()
    db.commit()
    db.refresh(item)
    return _to_dict(item)


@router.post("/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items = list(
        db.scalars(
            select(UserNotification).where(
                UserNotification.user_id == current_user.id,
                UserNotification.is_read.is_(False),
            )
        )
    )
    now = utcnow()
    for item in items:
        item.is_read = True
        item.read_at = now
    db.commit()
    return {"updated": len(items)}
