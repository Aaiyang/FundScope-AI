from __future__ import annotations

from fastapi import APIRouter

from . import (
    agents,
    auth,
    funds,
    health,
    holdings,
    market,
    mcp,
    news,
    notifications,
    portfolios,
    rag,
    scheduler,
    transactions,
    users,
    watchlist,
)


api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(funds.router)
api_router.include_router(market.router)
api_router.include_router(news.router)
api_router.include_router(notifications.router)
api_router.include_router(portfolios.router)
api_router.include_router(holdings.router)
api_router.include_router(transactions.router)
api_router.include_router(watchlist.router)
api_router.include_router(rag.router)
api_router.include_router(agents.router)
api_router.include_router(mcp.router)
api_router.include_router(scheduler.router)

__all__ = ["api_router"]
