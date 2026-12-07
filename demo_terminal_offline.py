"""端到端离线演示：不需要 API Key，也不消耗 token。

用脚本化的假模型（ScriptedProvider）驱动**真实的** run_terminal、AgentEngine、
四大工具和 TerminalReporter，完整走一遍「终端输入 -> 引擎循环 -> 工具执行 ->
终端汇报」的链路，用来验证终端模式本身是通的。

用法：
    python demo_terminal_offline.py
"""

from __future__ import annotations

import builtins
import io
import logging
import sys
from contextlib import redirect_stdout
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cmd.claw.main import run_terminal  # noqa: E402
from internal.engine.loop import AgentEngine  # noqa: E402
from internal.provider.interface import LLMProvider  # noqa: E402
from internal.schema.message import ActionResp, Message, ToolCall  # noqa: E402
from internal.tools import build_default_registry  # noqa: E402


class ScriptedProvider(LLMProvider):
    """按脚本返回预设回答，代替真实大模型。

    脚本内容就是"一个正常模型面对这个问题时会做出的两步动作"：
      第 1 步：模型决定调用 read_file 读 README.md
      第 2 步：模型读完观察结果，直接给出回答
    """

    def __init__(self, script: list[ActionResp]):
        self.script = list(script)
        self.calls: list[list[Message]] = []

    def chat(self, messages: list[Message], tools: list[dict] | None = None) -> ActionResp:
        self.calls.append(list(messages))
        if not self.script:
            return ActionResp(content="（脚本已用完）", tool_calls=[])
        return self.script.pop(0)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    work_dir = PROJECT_ROOT / "workspace"

    provider = ScriptedProvider(
        [
            ActionResp(
                content="我先读一下工作区里的 README.md。",
                tool_calls=[
                    ToolCall(
                        id="call_readme",
                        name="read_file",
                        arguments='{"path": "README.md"}',
                    )
                ],
            ),
            ActionResp(
                content=(
                    "README.md 写的是 py-tiny-claw 的说明：它是一个由 Provider、"
                    "Engine、Reporter 三部分组成的 Agent 引擎；引擎不自己 print，"
                    "而是通过 Reporter 的 4 个方法汇报，所以换汇报员就能换一种用法；"
                    "RUN_MODE 可在 terminal 和 feishu 之间切换；工作区里提供 "
                    "read_file / write_file / edit_file / bash 四个工具。"
                ),
                tool_calls=[],
            ),
        ]
    )

    engine = AgentEngine(provider, build_default_registry(work_dir), str(work_dir), False)

    # 用脚本代替键盘输入，跑完两次对话后 EOF 退出
    scripted_inputs = iter(
        [
            "帮我看一下当前工作目录下的 README.md 里面写了什么？",
            "exit",
        ]
    )

    def fake_input(prompt_text: str = "") -> str:
        try:
            value = next(scripted_inputs)
        except StopIteration:
            raise EOFError from None
        print(f"{prompt_text}{value}")
        return value

    original_input = builtins.input
    builtins.input = fake_input
    try:
        run_terminal(engine)
    finally:
        builtins.input = original_input

    print("\n" + "=" * 70)
    print("离线演示结束：以上为真实的 run_terminal / AgentEngine / 工具 / TerminalReporter 输出")
    print(f"模型调用次数: {len(provider.calls)}（由 ScriptedProvider 模拟，未消耗 token）")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())