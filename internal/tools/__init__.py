"""四大原语工具：read_file / write_file / edit_file / bash。

统一在这里导出，并用 build_default_registry() 一次性装配好注册表。
"""

from __future__ import annotations

from pathlib import Path

from internal.tools.base import Tool, ToolError, WorkspaceTool
from internal.tools.bash import BashTool
from internal.tools.edit_file import EditFileTool
from internal.tools.read_file import ReadFileTool
from internal.tools.registry import ToolRegistry
from internal.tools.write_file import WriteFileTool


def build_default_registry(work_dir: str | Path) -> ToolRegistry:
    """装配实验四完成的四大原语工具，工作区锁定在 work_dir。"""
    return (
        ToolRegistry()
        .register(ReadFileTool(work_dir))
        .register(WriteFileTool(work_dir))
        .register(EditFileTool(work_dir))
        .register(BashTool(work_dir))
    )


__all__ = [
    "Tool",
    "ToolError",
    "WorkspaceTool",
    "BashTool",
    "EditFileTool",
    "ReadFileTool",
    "WriteFileTool",
    "ToolRegistry",
    "build_default_registry",
]