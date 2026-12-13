import os
from typing import Any, Iterator

from dotenv import load_dotenv
from openai import OpenAI
from openai.types.chat import ChatCompletion, ChatCompletionChunk

load_dotenv()

DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"


class LLMClient:
    """通义千问（DashScope OpenAI 兼容模式）原生客户端封装。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("DASHSCOPE_API_KEY", "").strip()
        self.base_url = base_url or os.getenv("DASHSCOPE_BASE_URL", DEFAULT_BASE_URL).strip()
        self.model = model or os.getenv("DEFAULT_MODEL", DEFAULT_MODEL).strip()
        self._client: OpenAI | None = None

    def _get_client(self) -> OpenAI:
        if not self.api_key or self.api_key == "your_dashscope_api_key_here":
            raise ValueError("未配置有效的 DASHSCOPE_API_KEY，请在 .env 文件中填写后重试。")
        if self._client is None:
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.7,
    ) -> ChatCompletion:
        """非流式调用模型。"""
        kwargs: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
        return self._get_client().chat.completions.create(**kwargs)

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.7,
    ) -> Iterator[ChatCompletionChunk]:
        """流式调用模型，逐 chunk 返回。"""
        kwargs: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools
        return self._get_client().chat.completions.create(**kwargs)
