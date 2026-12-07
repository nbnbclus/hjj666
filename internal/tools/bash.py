"""bash：在工作区目录里执行一条命令。"""

from __future__ import annotations

import subprocess

from internal.schema.message import ToolResult
from internal.tools.base import WorkspaceTool


class BashTool(WorkspaceTool):
    name = "bash"
    description = (
        "在工作区目录里执行一条 shell 命令并返回退出码与输出（Windows 使用 cmd，"
        "macOS/Linux 使用系统默认 shell）。适合查目录、查网络、跑脚本。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的命令，例如 dir 或 ipconfig",
            },
            "timeout": {
                "type": "integer",
                "description": "超时秒数，默认 30",
            },
        },
        "required": ["command"],
    }

    def execute(self, args: dict) -> ToolResult:
        command = args.get("command", "")
        if not isinstance(command, str) or not command.strip():
            return ToolResult(output="command 不能为空", is_error=True)

        try:
            timeout = max(1, int(args.get("timeout") or 30))
        except (TypeError, ValueError):
            return ToolResult(output="timeout 必须是整数", is_error=True)

        self.work_dir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.work_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(output=f"命令超时（超过 {timeout} 秒）: {command}", is_error=True)
        except OSError as exc:
            return ToolResult(output=f"命令无法执行: {exc}", is_error=True)

        parts: list[str] = [f"退出码: {proc.returncode}"]
        if proc.stdout and proc.stdout.strip():
            parts.append(proc.stdout.rstrip())
        if proc.stderr and proc.stderr.strip():
            parts.append("[stderr]\n" + proc.stderr.rstrip())
        if len(parts) == 1:
            parts.append("(命令没有输出)")
        return ToolResult(output="\n".join(parts), is_error=proc.returncode != 0)