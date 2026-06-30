from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from .common import ORMModel


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    risk_preference: str = "balanced"


class LoginRequest(BaseModel):
    username: str
    password: str


class UserResponse(ORMModel):
    id: str
    username: str
    email: str
    risk_preference: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
