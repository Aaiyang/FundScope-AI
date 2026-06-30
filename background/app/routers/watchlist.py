from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..crud import watchlist as watchlist_crud
from ..dependencies import get_current_user, get_db
from ..market_service import sync_fund_data
from ..models import Fund, User, WatchlistGroup, WatchlistItem
from ..providers.eastmoney import MarketDataError
from ..schemas import (
    WatchlistGroupCreate,
    WatchlistGroupUpdate,
    WatchlistItemCreate,
    WatchlistItemUpdate,
)


router = APIRouter(prefix="/watchlist", tags=["watchlist"])


@router.get("/groups")
def list_watchlist_groups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return watchlist_crud.list_groups_with_items(db, current_user.id)


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_watchlist_group(
    payload: WatchlistGroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    max_order = max(
        db.scalars(select(WatchlistGroup.sort_order).where(WatchlistGroup.user_id == current_user.id)),
        default=-1,
    )
    group = WatchlistGroup(
        user_id=current_user.id,
        name=payload.name.strip(),
        sort_order=max_order + 1,
    )
    db.add(group)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="已存在同名自选分组") from exc
    return {"id": group.id, "name": group.name, "sort_order": group.sort_order}


@router.put("/groups/{group_id}")
def update_watchlist_group(
    group_id: str,
    payload: WatchlistGroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = watchlist_crud.group_owner(db, group_id, current_user.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(group, field, value.strip() if field == "name" else value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="已存在同名自选分组") from exc
    return {"id": group.id, "name": group.name, "sort_order": group.sort_order}


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist_group(
    group_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = watchlist_crud.group_owner(db, group_id, current_user.id)
    items = db.scalars(select(WatchlistItem).where(WatchlistItem.group_id == group_id))
    for item in items:
        db.delete(item)
    db.delete(group)
    db.commit()


@router.post("/groups/{group_id}/funds", status_code=status.HTTP_201_CREATED)
def add_watchlist_fund(
    group_id: str,
    payload: WatchlistItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    watchlist_crud.group_owner(db, group_id, current_user.id)
    if not db.get(Fund, payload.fund_code):
        try:
            sync_fund_data(db, payload.fund_code, 1095)
        except MarketDataError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    item = WatchlistItem(
        user_id=current_user.id,
        group_id=group_id,
        fund_code=payload.fund_code,
        notes=payload.notes,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该分组已包含此基金") from exc
    db.refresh(item)
    return watchlist_crud.item_payload(db, item)


@router.put("/items/{item_id}")
def update_watchlist_item(
    item_id: str,
    payload: WatchlistItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.id == item_id,
            WatchlistItem.user_id == current_user.id,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="自选基金不存在")
    if payload.group_id is not None:
        watchlist_crud.group_owner(db, payload.group_id, current_user.id)
        item.group_id = payload.group_id
    if payload.notes is not None:
        item.notes = payload.notes
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="目标分组已包含此基金") from exc
    db.refresh(item)
    return watchlist_crud.item_payload(db, item)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist_item(
    item_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.id == item_id,
            WatchlistItem.user_id == current_user.id,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="自选基金不存在")
    db.delete(item)
    db.commit()
