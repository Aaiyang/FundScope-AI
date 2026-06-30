from __future__ import annotations

from pydantic import BaseModel, Field


class WatchlistGroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class WatchlistGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    sort_order: int | None = Field(default=None, ge=0)


class WatchlistItemCreate(BaseModel):
    fund_code: str = Field(pattern=r"^\d{6}$")
    notes: str = Field(default="", max_length=500)


class WatchlistItemUpdate(BaseModel):
    group_id: str | None = None
    notes: str | None = Field(default=None, max_length=500)
