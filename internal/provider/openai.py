"""DeepSeek 实现：它兼容 OpenAI 的接口，所以直接用 openai 官方 SDK。

密钥只从环境变量 DEEPSEEK_API_KEY 读取，绝不写进代码。
"""

from __future__ import annotations

import os

from openai import OpenAI

from internal.provider.interface import LLMProvider, ProviderError
from internal.schema.message import ActionResp, Message, ToolCall


class DeepSeekProvider(LLMProvider):
    """DeepSeek 的 chat.completions 封装。"""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = "https://api.deepseek.com",
        temperature: float = 0.3,
        timeout: float = 120.0,
    ):
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "缺少环境变量 DEEPSEEK_API_KEY。\n"
                'Windows PowerShell: $env:DEEPSEEK_API_KEY="你的API Key"\n'
                'macOS / Linux:      export DEEPSEEK_API_KEY="你的API Key"'
            )
        # 模型名也可以用环境变量覆盖，方便换成 deepseek-reasoner 等
        self.model = model or os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
        self.temperature = temperature
        self.client = OpenAI(api_key=self.api_key, base_url=base_url, timeout=timeout)

    def chat(self, messages: list[Message], tools: list[dict] | None = None) -> ActionResp:
        payload: dict = {
            "model": self.model,
            "messages": [m.to_openai() for m in messages],
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            resp = self.client.chat.completions.create(**payload)
        except Exception as exc:  # 网络、鉴权、额度……统一包成 ProviderError
            raise ProviderError(f"调用模型失败: {exc}") from exc

        if not resp.choices:
            raise ProviderError("模型没有返回任何 choice")

        raw = resp.choices[0].message
        calls = [
            ToolCall(
                id=c.id or f"call_{idx}",
                name=c.function.name,
                arguments=c.function.arguments or "{}",
            )
            for idx, c in enumerate(raw.tool_calls or [])
        ]
        return ActionResp(content=raw.content or "", tool_calls=calls)