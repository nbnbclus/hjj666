"""工具注册表：把模型给出的 tool_call 变成真正的函数调用。"""

from __future__ import annotations

import json
import logging

from internal.schema.message import ToolCall, ToolResult
from internal.tools.base import Tool

log = logging.getLogger("tools.registry")


class ToolRegistry:
    """名字 -> 工具 的映射，同时负责把工具包装成 function schema 交给模型。"""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> "ToolRegistry":
        if not tool.name:
            raise ValueError(f"工具 {type(tool).__name__} 没有声明 name")
        if tool.name in self._tools:
            raise ValueError(f"工具重名: {tool.name}")
        self._tools[tool.name] = tool
        log.debug("注册工具: %s", tool.name)
        return self

    @property
    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    @property
    def names(self) -> list[str]:
        return list(self._tools)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def function_schemas(self) -> list[dict]:
        return [tool.function_schema for tool in self._tools.values()]

    def execute(self, call: ToolCall) -> ToolResult:
        """执行一次工具调用。任何异常都转成 is_error=True 的结果，绝不把引擎打崩。"""
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(
                output=f"未知工具: {call.name}（可用工具：{', '.join(self._tools) or '无'}）",
                is_error=True,
            )

        try:
            args = json.loads(call.arguments) if call.arguments and call.arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return ToolResult(
                output=f"参数不是合法 JSON: {exc}；原始参数: {call.arguments!r}",
                is_error=True,
            )

        if not isinstance(args, dict):
            return ToolResult(
                output=f"参数必须是 JSON 对象，收到的是 {type(args).__name__}",
                is_error=True,
            )

        try:
            result = tool.execute(args)
        except Exception as exc:  # 预期的 ToolError + 任何意外，都变成一条错误观察
            log.warning("[Registry] 工具 %s 执行失败: %s", call.name, exc)
            return ToolResult(output=f"{type(exc).__name__}: {exc}", is_error=True)

        if not isinstance(result, ToolResult):
            return ToolResult(output=str(result))
        return result