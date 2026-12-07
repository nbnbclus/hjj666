"""引擎内部的消息结构：与具体的模型厂商解耦。

引擎只认识这里的 Message / ToolCall / ActionResp / ToolResult，
"怎么变成 OpenAI 接口的 JSON"由各自的 to_openai() 负责。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ToolCall:
    """模型请求的一次工具调用。"""

    id: str
    name: str
    arguments: str  # 原始 JSON 字符串，例如 '{"path": "README.md"}'

    def to_openai(self) -> dict:
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.arguments},
        }


@dataclass
class Message:
    """上下文里的一条消息。role 取 system / user / assistant / tool。"""

    role: str
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""
    name: str = ""

    def to_openai(self) -> dict:
        payload: dict = {"role": self.role}
        if self.tool_calls:
            # assistant 带工具调用时 content 允许为空字符串
            payload["content"] = self.content or ""
            payload["tool_calls"] = [c.to_openai() for c in self.tool_calls]
        else:
            payload["content"] = self.content
        if self.tool_call_id:
            payload["tool_call_id"] = self.tool_call_id
        if self.name:
            payload["name"] = self.name
        return payload


@dataclass
class ActionResp:
    """一次模型调用的结果：说明文字 + 可能的多个工具调用。"""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass
class ToolResult:
    """一次工具执行的结果。"""

    output: str
    is_error: bool = False