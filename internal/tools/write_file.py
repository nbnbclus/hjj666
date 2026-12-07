"""write_file：把内容写入工作区里的文件（覆盖写入）。"""

from __future__ import annotations

from internal.schema.message import ToolResult
from internal.tools.base import WorkspaceTool


class WriteFileTool(WorkspaceTool):
    name = "write_file"
    description = "把内容写入工作区内的文件；父目录不存在会自动创建，已存在则整体覆盖。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "相对工作区的文件路径，例如 notes/plan.md",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整文本内容",
            },
        },
        "required": ["path", "content"],
    }

    def execute(self, args: dict) -> ToolResult:
        path = self.resolve(args.get("path", ""))
        content = args.get("content", "")
        if not isinstance(content, str):
            content = str(content)

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            existed = path.exists()
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            return ToolResult(output=f"写入失败: {exc}", is_error=True)

        action = "覆盖写入" if existed else "新建"
        return ToolResult(
            output=f"已{action} {self.relative(path)}，共 {len(content)} 个字符"
        )