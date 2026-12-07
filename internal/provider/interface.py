"""LLM 供应商抽象：引擎只依赖这个接口，换模型不改引擎。"""

from __future__ import annotations

from abc import ABC, abstractmethod

from internal.schema.message import ActionResp, Message


class ProviderError(RuntimeError):
    """调用模型失败（网络、额度、返回格式等）。"""


class LLMProvider(ABC):
    """一份"模型岗位说明书"：只要会 chat 就能给引擎用。"""

    @abstractmethod
    def chat(self, messages: list[Message], tools: list[dict] | None = None) -> ActionResp:
        """问一次模型。

        Args:
            messages: 完整上下文。
            tools: OpenAI 风格的 function 列表；传 None 表示"剥夺工具访问权"
                   （慢思考阶段用，模型只能想、不能动手）。

        Returns:
            ActionResp：模型这次说的话，以及它想调用的工具。
        """
        ...