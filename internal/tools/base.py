"""工具基类：每个工具都自带 OpenAI function schema，并共享工作区沙箱。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from internal.schema.message import ToolResult


class ToolError(Exception):
    """工具执行中可以预期的错误：参数不对、路径越界、文件不存在等。"""


class Tool(ABC):
    """四大原语工具的共同父类。"""

    name: str = ""
    description: str = ""
    parameters: dict = {"type": "object", "properties": {}}

    @property
    def function_schema(self) -> dict:
        """给模型看的"工具说明书"。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    @abstractmethod
    def execute(self, args: dict) -> ToolResult:
        """执行工具。args 是模型给出的参数（已经 json.loads 成 dict）。"""
        ...


class WorkspaceTool(Tool):
    """文件类工具共享的"工作区沙箱"：只能碰 work_dir 里面的文件。

    Agent 能写文件、能执行命令，所以必须有边界：所有路径先 resolve，
    再检查是否仍然落在工作区目录内，越界直接拒绝。
    """

    def __init__(self, work_dir: str | Path):
        self.work_dir = Path(work_dir).resolve()

    def resolve(self, raw_path: str) -> Path:
        if raw_path is None or not str(raw_path).strip():
            raise ToolError("参数 path 不能为空")
        candidate = Path(str(raw_path).strip())
        if not candidate.is_absolute():
            candidate = self.work_dir / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.work_dir)
        except ValueError:
            raise ToolError(
                f"路径越界：{raw_path!r} 不在工作区 {self.work_dir} 内，已拒绝"
            ) from None
        return resolved

    def relative(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.work_dir)).replace("\\", "/")
        except ValueError:
            return str(path)