from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections import Counter
from urllib.parse import urlparse
from typing import Iterable, Protocol

from langchain_core.embeddings import Embeddings

from ..config import settings

try:
    from langchain_ollama import OllamaEmbeddings
except Exception as exc:  # pragma: no cover - 依赖缺失时按 provider 显式报错
    OllamaEmbeddings = None  # type: ignore[assignment]
    _OLLAMA_IMPORT_ERROR: Exception | None = exc
else:
    _OLLAMA_IMPORT_ERROR = None

try:
    from langchain_openai import OpenAIEmbeddings
except Exception as exc:  # pragma: no cover
    OpenAIEmbeddings = None  # type: ignore[assignment]
    _OPENAI_EMBEDDING_IMPORT_ERROR: Exception | None = exc
else:
    _OPENAI_EMBEDDING_IMPORT_ERROR = None


class EmbeddingError(RuntimeError):
    """Raised when the configured LangChain embedding provider cannot return vectors."""


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def lexical_terms(text: str) -> list[str]:
    normalized = normalize_text(text)
    words = re.findall(r"[a-z0-9]{2,}|[\u4e00-\u9fff]", normalized)
    chinese_bigrams = [
        normalized[i : i + 2]
        for i in range(len(normalized) - 1)
        if re.match(r"^[\u4e00-\u9fff]{2}$", normalized[i : i + 2])
    ]
    chinese_trigrams = [
        normalized[i : i + 3]
        for i in range(len(normalized) - 2)
        if re.match(r"^[\u4e00-\u9fff]{3}$", normalized[i : i + 3])
    ]
    return words + chinese_bigrams + chinese_trigrams


def token_counts(text: str) -> Counter:
    return Counter(lexical_terms(text))


def cosine_sparse(left: Counter, right: Counter) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(key, 0) for key, value in left.items())
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def _stable_hash(value: str) -> int:
    return int(hashlib.blake2b(value.encode("utf-8"), digest_size=8).hexdigest(), 16)


class EmbeddingProvider(Protocol):
    name: str

    @property
    def dimension(self) -> int:
        ...

    def embed(self, text: str) -> list[float]:
        ...

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        ...


class HashingEmbeddingProvider(Embeddings):
    """Explicit local dev/test LangChain Embeddings provider.

    This provider is only used when FUND_EMBEDDING_PROVIDER=hashing. It is not
    an automatic fallback for Ollama or remote embedding failures.
    """

    def __init__(self, model: str | None = None, dimension: int | None = None) -> None:
        self.name = model or settings.embedding_model or "fundscope-hashing-v1"
        self._dimension = dimension or settings.embedding_dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> list[float]:
        return self.embed_query(text)

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return self.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for term, weight in token_counts(text).items():
            hashed = _stable_hash(term)
            index = hashed % self.dimension
            sign = 1.0 if ((hashed >> 8) & 1) else -1.0
            vector[index] += sign * (1.0 + math.log(weight))
        return normalize_vector(vector)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]


class LangChainEmbeddingProvider:
    """Adapter around a real LangChain Embeddings instance."""

    def __init__(self, *, name: str, embeddings: Embeddings, fallback_dimension: int) -> None:
        self.name = name
        self.embeddings = embeddings
        self._dimension = fallback_dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> list[float]:
        try:
            vector = self.embeddings.embed_query(text)
        except Exception as exc:
            raise EmbeddingError(_embedding_error_message("query", self.name, exc)) from exc
        self._dimension = len(vector)
        return normalize_vector(vector)

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            vectors = self.embeddings.embed_documents(texts)
        except Exception as exc:
            raise EmbeddingError(_embedding_error_message("documents", self.name, exc)) from exc
        if len(vectors) != len(texts):
            raise EmbeddingError("LangChain embedding 返回的向量数量与输入数量不一致。")
        if vectors:
            self._dimension = len(vectors[0])
        return [normalize_vector(vector) for vector in vectors]


def _build_ollama_embeddings() -> Embeddings:
    if OllamaEmbeddings is None:
        raise EmbeddingError(
            "LangChain Ollama embedding 依赖未安装，请安装 langchain-ollama。"
            f" 原始错误：{_OLLAMA_IMPORT_ERROR}"
        )
    _ensure_no_proxy_for_local_ollama(settings.ollama_base_url)
    try:
        return _new_ollama_embeddings()
    except Exception as exc:
        raise EmbeddingError(f"初始化 OllamaEmbeddings 失败：{exc}") from exc


def _new_ollama_embeddings() -> Embeddings:
    base_kwargs = {
        "model": settings.embedding_model,
        "base_url": settings.ollama_base_url,
    }
    try:
        return OllamaEmbeddings(
            **base_kwargs,
            client_kwargs={
                "timeout": settings.embedding_timeout_seconds,
                "trust_env": False,
            },
        )
    except Exception:
        # 兼容旧版 langchain-ollama：部分版本不支持 client_kwargs。
        # NO_PROXY 已在 _ensure_no_proxy_for_local_ollama 设置，不会换 provider。
        return OllamaEmbeddings(**base_kwargs)


def _ensure_no_proxy_for_local_ollama(base_url: str) -> None:
    host = (urlparse(base_url).hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        return
    required = ["127.0.0.1", "localhost", "::1"]
    for key in ("NO_PROXY", "no_proxy"):
        current = os.environ.get(key, "")
        parts = [item.strip() for item in current.split(",") if item.strip()]
        changed = False
        for item in required:
            if item not in parts:
                parts.append(item)
                changed = True
        if changed or not current:
            os.environ[key] = ",".join(parts)


def _embedding_error_message(action: str, model: str, exc: Exception) -> str:
    reason = str(exc).strip() or exc.__class__.__name__
    message = (
        f"LangChain embedding {action} 调用失败；provider={settings.embedding_provider}；"
        f"model={model}；base_url={settings.ollama_base_url if settings.embedding_provider == 'ollama' else settings.embedding_base_url}；"
        f"原因：{reason}"
    )
    if settings.embedding_provider == "ollama" and "502" in reason:
        message += (
            "。502 通常表示本地 Ollama 请求被系统代理/网关拦截，或 Ollama 服务加载 embedding 模型失败。"
            "系统已为本地 Ollama 设置 NO_PROXY=127.0.0.1,localhost,::1；"
            "如果仍失败，请直接测试 Ollama /api/embed，并检查模型是否已拉取、Ollama 日志和本机代理设置。"
        )
    return message


def _build_openai_embeddings() -> Embeddings:
    if OpenAIEmbeddings is None:
        raise EmbeddingError(
            "LangChain OpenAI embedding 依赖未安装，请安装 langchain-openai。"
            f" 原始错误：{_OPENAI_EMBEDDING_IMPORT_ERROR}"
        )
    if not settings.embedding_base_url or not settings.embedding_api_key:
        raise EmbeddingError("远程 embedding 未配置，请设置 FUND_EMBEDDING_BASE_URL 和 FUND_EMBEDDING_API_KEY。")
    try:
        return OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.embedding_api_key,
            base_url=settings.embedding_base_url,
            timeout=settings.embedding_timeout_seconds,
        )
    except Exception as exc:
        raise EmbeddingError(f"初始化 OpenAIEmbeddings 失败：{exc}") from exc


def get_embedding_provider() -> EmbeddingProvider:
    provider_name = settings.embedding_provider.strip().lower()
    if provider_name == "ollama":
        return LangChainEmbeddingProvider(
            name=settings.embedding_model,
            embeddings=_build_ollama_embeddings(),
            fallback_dimension=settings.embedding_dimension,
        )
    if provider_name in {"openai_compatible", "remote", "openai"}:
        return LangChainEmbeddingProvider(
            name=settings.embedding_model,
            embeddings=_build_openai_embeddings(),
            fallback_dimension=settings.embedding_dimension,
        )
    if provider_name == "hashing":
        return HashingEmbeddingProvider()
    raise EmbeddingError(f"不支持的 embedding provider：{settings.embedding_provider}")


embedding_provider = get_embedding_provider()


def normalize_vector(vector: Iterable[float]) -> list[float]:
    values = [float(item) for item in vector]
    norm = math.sqrt(sum(item * item for item in values))
    if not norm:
        return values
    return [round(item / norm, 8) for item in values]


def cosine_dense(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right))


def dumps_embedding(vector: list[float]) -> str:
    return json.dumps(vector, separators=(",", ":"))


def loads_embedding(value: str | None) -> list[float]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [float(item) for item in parsed]


def pgvector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{item:.8f}" for item in vector) + "]"
