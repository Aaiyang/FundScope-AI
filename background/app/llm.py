from __future__ import annotations

from typing import Any

from .config import settings

try:
    from langchain.chat_models import init_chat_model
    from langchain_core.prompts import ChatPromptTemplate
except Exception as exc:  # pragma: no cover - 依赖缺失时运行期给出明确错误
    init_chat_model = None  # type: ignore[assignment]
    ChatPromptTemplate = Any  # type: ignore[misc,assignment]
    _LANGCHAIN_LLM_IMPORT_ERROR: Exception | None = exc
else:
    _LANGCHAIN_LLM_IMPORT_ERROR = None


class LLMError(RuntimeError):
    """Raised when the configured LangChain chat model cannot return content."""


class LangChainLLMClient:
    """LangChain chat model client based on init_chat_model.

    本项目的大模型调用统一从这里进入：
    - 不再直接使用 httpx 拼 OpenAI-compatible 请求；
    - 不再维护自定义消息结构；
    - Prompt 在调用侧使用 ChatPromptTemplate；
    - 模型失败必须抛出 LLMError，由上层显式返回失败。
    """

    def __init__(
        self,
        *,
        provider: str,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout_seconds: float,
    ) -> None:
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds
        self._model_cache: Any | None = None

    @property
    def enabled(self) -> bool:
        return self.disabled_reason == ""

    @property
    def disabled_reason(self) -> str:
        if _LANGCHAIN_LLM_IMPORT_ERROR is not None or init_chat_model is None:
            return (
                "LangChain 大模型依赖未安装，无法调用 init_chat_model。"
                "请安装 background/requirements.txt 中的 langchain 和 langchain-openai。"
                f" 原始错误：{_LANGCHAIN_LLM_IMPORT_ERROR}"
            )
        if self.provider not in {"openai", "openai_compatible", "deepseek"}:
            return (
                "LLM 未启用：FUND_LLM_PROVIDER 必须是 openai、openai_compatible 或 deepseek，"
                f"当前为 {self.provider!r}。"
            )
        if not self.base_url or not self.api_key or not self.model:
            return "LLM 未启用，请配置 FUND_LLM_BASE_URL、FUND_LLM_API_KEY 和 FUND_LLM_MODEL。"
        return ""

    @property
    def generator_name(self) -> str:
        return f"langchain:init_chat_model:{self.provider}:{self.model}"

    def _model_provider(self) -> str:
        # DeepSeek 暴露 OpenAI-compatible chat completions API，LangChain 侧走 openai provider。
        if self.provider in {"deepseek", "openai_compatible", "openai"}:
            return "openai"
        raise LLMError(self.disabled_reason)

    def _base_model(self) -> Any:
        if not self.enabled:
            raise LLMError(self.disabled_reason)
        if self._model_cache is None:
            self._model_cache = init_chat_model(
                self.model,
                model_provider=self._model_provider(),
                api_key=self.api_key,
                base_url=self.base_url,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=self.timeout_seconds,
            )
        return self._model_cache

    def _bound_model(self, *, temperature: float | None, max_tokens: int | None) -> Any:
        model = self._base_model()
        overrides: dict[str, Any] = {}
        if temperature is not None:
            overrides["temperature"] = temperature
        if max_tokens is not None:
            overrides["max_tokens"] = max_tokens
        return model.bind(**overrides) if overrides else model

    def invoke_prompt(
        self,
        prompt: Any,
        variables: dict[str, Any],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        try:
            chain = prompt | self._bound_model(temperature=temperature, max_tokens=max_tokens)
            response = chain.invoke(variables)
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"LangChain 大模型调用失败：{exc}") from exc
        return self._extract_content(response)

    def invoke_messages(
        self,
        messages: list[Any],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        try:
            response = self._bound_model(temperature=temperature, max_tokens=max_tokens).invoke(messages)
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"LangChain 大模型调用失败：{exc}") from exc
        return self._extract_content(response)

    def _extract_content(self, response: Any) -> str:
        content = getattr(response, "content", response)
        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    value = item.get("text") or item.get("content")
                    if value:
                        parts.append(str(value))
            text = "\n".join(parts).strip()
        else:
            text = str(content).strip()

        if not text:
            raise LLMError("LangChain 大模型返回内容为空。")
        return text


llm_client = LangChainLLMClient(
    provider=settings.llm_provider,
    base_url=settings.llm_base_url,
    api_key=settings.llm_api_key,
    model=settings.llm_model,
    temperature=settings.llm_temperature,
    max_tokens=settings.llm_max_tokens,
    timeout_seconds=settings.llm_timeout_seconds,
)


__all__ = ["LLMError", "LangChainLLMClient", "ChatPromptTemplate", "llm_client"]
