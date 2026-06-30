from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..market_service import get_fund_metrics
from ..models import Fund, FundNav, WatchlistGroup, WatchlistItem


def group_owner(db: Session, group_id: str, user_id: str) -> WatchlistGroup:
    group = db.scalar(
        select(WatchlistGroup).where(
            WatchlistGroup.id == group_id,
            WatchlistGroup.user_id == user_id,
        )
    )
    if not group:
        raise HTTPException(status_code=404, detail="自选分组不存在")
    return group


def item_payload(db: Session, item: WatchlistItem) -> dict:
    fund = db.get(Fund, item.fund_code)
    metrics = get_fund_metrics(db, item.fund_code)
    latest = db.scalar(
        select(FundNav)
        .where(FundNav.fund_code == item.fund_code)
        .order_by(FundNav.nav_date.desc())
        .limit(1)
    )
    return {
        "id": item.id,
        "group_id": item.group_id,
        "fund_code": item.fund_code,
        "fund_name": fund.fund_name if fund else item.fund_code,
        "fund_type": fund.fund_type if fund else "",
        "latest_nav": latest.unit_nav if latest else None,
        "nav_date": latest.nav_date.isoformat() if latest else None,
        "notes": item.notes,
        "created_at": item.created_at,
        **metrics,
    }


def list_groups_with_items(db: Session, user_id: str) -> list[dict]:
    groups = list(
        db.scalars(
            select(WatchlistGroup)
            .where(WatchlistGroup.user_id == user_id)
            .order_by(WatchlistGroup.sort_order, WatchlistGroup.created_at)
        )
    )
    result = []
    for group in groups:
        items = list(
            db.scalars(
                select(WatchlistItem)
                .where(WatchlistItem.group_id == group.id, WatchlistItem.user_id == user_id)
                .order_by(WatchlistItem.created_at)
            )
        )
        result.append(
            {
                "id": group.id,
                "name": group.name,
                "sort_order": group.sort_order,
                "item_count": len(items),
                "items": [item_payload(db, item) for item in items],
            }
        )
    return result
