from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    portfolio_id: str
    fund_code: str = Field(pattern=r"^\d{6}$")
    transaction_type: str
    transaction_date: date
    amount: float = Field(default=0, ge=0)
    shares: float = Field(default=0, ge=0)
    nav: float = Field(default=0, ge=0)
    fee: float = Field(default=0, ge=0)
    notes: str = ""


class TransactionUpdate(BaseModel):
    transaction_type: str | None = None
    transaction_date: date | None = None
    amount: float | None = Field(default=None, ge=0)
    shares: float | None = Field(default=None, ge=0)
    nav: float | None = Field(default=None, ge=0)
    fee: float | None = Field(default=None, ge=0)
    notes: str | None = None
