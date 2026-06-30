from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from typing import Any

from redis import Redis
from redis.exceptions import RedisError

from .config import settings

REDIS_URL = settings.redis_url
CACHE_PREFIX = settings.cache_prefix


def cache_key(*parts: object) -> str:
    normalized = [str(part).replace(" ", "_") for part in parts]
    return ":".join([CACHE_PREFIX, *normalized])


def hashed_cache_key(namespace: str, payload: Any) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return cache_key(namespace, digest)


@lru_cache(maxsize=1)
def get_redis() -> Redis | None:
    if not REDIS_URL:
        return None
    return Redis.from_url(
        REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.8,
        health_check_interval=30,
    )


def redis_status() -> dict[str, Any]:
    client = get_redis()
    if client is None:
        return {"status": "disabled"}
    try:
        return {
            "status": "ok" if client.ping() else "unavailable",
            "url": REDIS_URL.rsplit("/", 1)[-1],
        }
    except RedisError:
        return {"status": "unavailable"}


def get_json(key: str) -> Any | None:
    client = get_redis()
    if client is None:
        return None
    try:
        value = client.get(key)
        return json.loads(value) if value is not None else None
    except (RedisError, json.JSONDecodeError, TypeError):
        return None


def set_json(key: str, value: Any, ttl_seconds: int) -> bool:
    client = get_redis()
    if client is None:
        return False
    try:
        client.setex(
            key,
            ttl_seconds,
            json.dumps(value, ensure_ascii=False, default=str),
        )
        return True
    except (RedisError, TypeError, ValueError):
        return False


def delete_keys(*keys: str) -> None:
    client = get_redis()
    if client is None or not keys:
        return
    try:
        client.delete(*keys)
    except RedisError:
        return


def delete_pattern(pattern: str) -> None:
    client = get_redis()
    if client is None:
        return
    try:
        batch: list[str] = []
        for key in client.scan_iter(match=pattern, count=100):
            batch.append(key)
            if len(batch) >= 100:
                client.delete(*batch)
                batch.clear()
        if batch:
            client.delete(*batch)
    except RedisError:
        return


def invalidate_portfolio(user_id: str, portfolio_id: str) -> None:
    delete_keys(
        cache_key("portfolio", "summary", user_id, portfolio_id),
        cache_key("portfolio", "holdings", user_id, portfolio_id),
    )
