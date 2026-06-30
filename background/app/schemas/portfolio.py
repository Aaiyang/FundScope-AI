from __future__ import annotations

from datetime import datetime

from pydantic import Field

from .common import ORMModel


class PortfolioResponse(ORMModel):
    id: str
    user_id: str
    name: str
    description: str
    created_at: datetime


class HoldingCreate(ORMModel):
    fund_code: str = Field(pattern=r"^\d{6}$")
    shares: float = Field(gt=0)
    cost_amount: float = Field(ge=0)
    account_type: str = "场外基金"
    notes: str = ""


class HoldingUpdate(ORMModel):
    shares: float | None = Field(default=None, gt=0)
    cost_amount: float | None = Field(default=None, ge=0)
    account_type: str | None = None
    notes: str | None = None
