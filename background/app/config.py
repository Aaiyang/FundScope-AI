from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / "background" / ".env")


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    database_url: str = os.getenv(
        "FUND_DATABASE_URL",
        f"sqlite:///{((PROJECT_ROOT / 'data') / 'fund_manager.db').as_posix()}",
    )
    redis_url: str = os.getenv("FUND_REDIS_URL", "redis://127.0.0.1:6379/0").strip()
    cache_prefix: str = os.getenv("FUND_CACHE_PREFIX", "fund-manager").strip() or "fund-manager"
    jwt_secret: str = os.getenv("FUND_JWT_SECRET", "change-this-secret-in-production")
    jwt_algorithm: str = "HS256"
    token_expire_minutes: int = int(os.getenv("FUND_TOKEN_EXPIRE_MINUTES", "1440"))
    embedding_provider: str = os.getenv("FUND_EMBEDDING_PROVIDER", "hashing").strip() or "hashing"
    embedding_model: str = os.getenv("FUND_EMBEDDING_MODEL", "fundscope-hashing-v1").strip() or "fundscope-hashing-v1"
    embedding_dimension: int = int(os.getenv("FUND_EMBEDDING_DIM", "384"))
    embedding_base_url: str = os.getenv("FUND_EMBEDDING_BASE_URL", "").strip().rstrip("/")
    embedding_api_key: str = os.getenv("FUND_EMBEDDING_API_KEY", "").strip()
    ollama_base_url: str = os.getenv("FUND_OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    embedding_timeout_seconds: float = float(os.getenv("FUND_EMBEDDING_TIMEOUT_SECONDS", "60"))
    llm_provider: str = os.getenv("FUND_LLM_PROVIDER", "template").strip().lower() or "template"
    llm_base_url: str = os.getenv("FUND_LLM_BASE_URL", "").strip().rstrip("/")
    llm_api_key: str = os.getenv("FUND_LLM_API_KEY", "").strip()
    llm_model: str = os.getenv("FUND_LLM_MODEL", "").strip()
    llm_temperature: float = float(os.getenv("FUND_LLM_TEMPERATURE", "0.2"))
    llm_max_tokens: int = int(os.getenv("FUND_LLM_MAX_TOKENS", "4096"))
    llm_timeout_seconds: float = float(os.getenv("FUND_LLM_TIMEOUT_SECONDS", "120"))
    scheduler_enabled: bool = os.getenv("FUND_SCHEDULER_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
    schedule_estimate_time: str = os.getenv("FUND_SCHEDULE_ESTIMATE_TIME", "15:30").strip() or "15:30"
    schedule_nav_time: str = os.getenv("FUND_SCHEDULE_NAV_TIME", "21:00").strip() or "21:00"
    schedule_news_time: str = os.getenv("FUND_SCHEDULE_NEWS_TIME", "08:30").strip() or "08:30"
    schedule_announcement_interval_minutes: int = int(
        os.getenv("FUND_SCHEDULE_ANNOUNCEMENT_INTERVAL_MINUTES", "60")
    )
    app_title: str = "多 Agent 智能基金分析系统 MVP"
    app_version: str = "0.1.0"
    app_description: str = "FastAPI + SQLAlchemy + LangGraph + 基础 RAG 的可运行 MVP"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
