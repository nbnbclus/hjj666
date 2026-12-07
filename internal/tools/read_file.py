"""read_file：读取工作区里的文本文件，返回带行号的内容。"""

from __future__ import annotations

from internal.schema.message import ToolResult
from internal.tools.base import WorkspaceTool


class ReadFileTool(WorkspaceTool):
    name = "read_file"
    description = "读取工作区内的一个文本文件，返回带行号的内容。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "相对工作区的文件路径，例如 README.md",
            },
            "offset": {
                "type": "integer",
                "description": "从第几行开始读（从 1 开始），默认 1",
            },
            "limit": {
                "type": "integer",
                "description": "最多读多少行，默认 400",
            },
        },
        "required": ["path"],
    }

    def execute(self, args: dict) -> ToolResult:
        path = self.resolve(args.get("path", ""))
        if not path.exists():
            return ToolResult(output=f"文件不存在: {args.get('path')!r}", is_error=True)
        if not path.is_file():
            return ToolResult(output=f"不是普通文件: {args.get('path')!r}", is_error=True)

        try:
            offset = max(1, int(args.get("offset") or 1))
            limit = max(1, int(args.get("limit") or 400))
        except (TypeError, ValueError):
            return ToolResult(output="offset / limit 必须是整数", is_error=True)

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ToolResult(output=f"读取失败: {exc}", is_error=True)

        lines = text.splitlines()
        chunk = lines[offset - 1 : offset - 1 + limit]
        if not chunk:
            return ToolResult(
                output=f"{self.relative(path)} 共 {len(lines)} 行，第 {offset} 行之后没有内容。"
            )

        numbered = "\n".join(
            f"{offset + i:>4}| {line}" for i, line in enumerate(chunk)
        )
        end = offset + len(chunk) - 1
        return ToolResult(
            output=f"{self.relative(path)} 共 {len(lines)} 行，显示第 {offset}-{end} 行:\n{numbered}"
        )