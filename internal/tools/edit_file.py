"""edit_file：在文件里精确替换一段文字（要求 old_string 唯一）。"""

from __future__ import annotations

from internal.schema.message import ToolResult
from internal.tools.base import WorkspaceTool


class EditFileTool(WorkspaceTool):
    name = "edit_file"
    description = "把文件里唯一出现的一段文字替换成新内容；old_string 必须与文件内容完全一致且只出现一次。"
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "相对工作区的文件路径",
            },
            "old_string": {
                "type": "string",
                "description": "要被替换的原文字（必须唯一）",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的新文字",
            },
        },
        "required": ["path", "old_string", "new_string"],
    }

    def execute(self, args: dict) -> ToolResult:
        path = self.resolve(args.get("path", ""))
        old_string = args.get("old_string", "")
        new_string = args.get("new_string", "")

        if not isinstance(old_string, str) or old_string == "":
            return ToolResult(output="old_string 不能为空", is_error=True)
        if not isinstance(new_string, str):
            new_string = str(new_string)

        if not path.exists() or not path.is_file():
            return ToolResult(output=f"文件不存在: {args.get('path')!r}", is_error=True)

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ToolResult(output=f"读取失败: {exc}", is_error=True)

        count = text.count(old_string)
        if count == 0:
            return ToolResult(
                output="文件里没有找到 old_string，请先用 read_file 确认原文（注意空格与换行）",
                is_error=True,
            )
        if count > 1:
            return ToolResult(
                output=f"old_string 在文件里出现了 {count} 次，请提供更长的唯一片段",
                is_error=True,
            )

        try:
            path.write_text(text.replace(old_string, new_string, 1), encoding="utf-8")
        except OSError as exc:
            return ToolResult(output=f"写入失败: {exc}", is_error=True)

        return ToolResult(
            output=f"已修改 {self.relative(path)}：替换 1 处，{len(old_string)} 个字符 -> {len(new_string)} 个字符"
        )