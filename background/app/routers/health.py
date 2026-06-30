from __future__ import annotations

from fastapi import APIRouter

from ..cache import redis_status
from ..config import settings


router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "version": settings.app_version,
        "mode": "mvp-demo",
        "redis": redis_status(),
    }
