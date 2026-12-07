"""离线验证脚本（终端模式）—— 不调用大模型、不消耗 token。

覆盖的内容：
1. `TerminalReporter`：参数换行符转义成一行、超过 150 字截断、空内容不打印
2. `run_terminal` 的对话循环：正常提问、空输入跳过、exit/quit 退出、
   EOFError/KeyboardInterrupt 退出、引擎报错不中断程序
3. `RUN_MODE` 已经切到 terminal
4. 终端模式下引擎同样在 4 个关键时刻通知汇报员

运行：
    python test_terminal.py
"""

from __future__ import annotations

import io
import sys
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cmd.claw.main import RUN_MODE, run_terminal
from internal.engine.loop import AgentEngine
from internal.engine.reporter import Reporter
from internal.engine.terminal_reporter import TerminalReporter, new_terminal_reporter
from internal.provider.interface import LLMProvider
from internal.schema.message import ActionResp, Message, ToolCall
from internal.tools import build_default_registry

TESTS: list = []


def test(fn):
    TESTS.append(fn)
    return fn


def capture(fn) -> str:
    """执行 fn，把它 print 的东西全部抓回来。"""
    buf = io.StringIO()
    with redirect_stdout(buf):
        fn()
    return buf.getvalue()


class RecordingEngine:
    """假的引擎：记录"被问了什么、用了哪个汇报员"，可以让它崩一次。"""

    def __init__(self, exc: Exception | None = None):
        self.calls: list[tuple[str, object]] = []
        self.exc = exc

    def run(self, prompt: str, reporter=None):
        self.calls.append((prompt, reporter))
        if self.exc is not None:
            exc, self.exc = self.exc, None
            raise exc


DEPTH = 0  # 用不到，占位避免误删


# ----------------------------------------------------------------------
# 1. TerminalReporter
# ----------------------------------------------------------------------
@test
def terminal_reporter_escapes_newlines():
    reporter = new_terminal_reporter()
    assert isinstance(reporter, TerminalReporter)

    args = '{"path": "notes/a.md", "content": "第一行\n第二行"}'
    out = capture(lambda: reporter.on_tool_call("write_file", args))

    assert out.startswith("[🛠️ 调用工具] write_file\n"), repr(out)
    assert out.count("\n") == 2, f"参数必须压成一行显示，实际输出: {out!r}"
    assert "\\n" in out, "参数里的换行符要转义成 \\n 才不会被终端吃掉"
    assert "\n第二行" not in out, "真正的换行符不能出现在参数里"


@test
def terminal_reporter_truncates_long_args_at_150():
    reporter = new_terminal_reporter()

    # 正好 150 字符：不截断
    exact = "a" * 150
    out = capture(lambda: reporter.on_tool_call("bash", exact))
    assert "已截断" not in out, "正好 150 字符不应该被截断"

    # 超过 150 字符：截断并追加提示
    long_args = "b" * 300
    out = capture(lambda: reporter.on_tool_call("write_file", long_args))
    expected = "    参数: " + "b" * 150 + "... (已截断)"
    assert expected in out, f"截断结果不对: {out!r}"


@test
def terminal_reporter_reports_tool_result():
    reporter = new_terminal_reporter()

    out = capture(lambda: reporter.on_tool_result("bash", "命令不存在", True))
    assert out == "[❌ 执行失败] bash\n    错误: 命令不存在\n", repr(out)

    out = capture(lambda: reporter.on_tool_result("bash", "", True))
    assert out == "[❌ 执行失败] bash\n", "错误内容为空时只打印标题"

    out = capture(lambda: reporter.on_tool_result("read_file", "（一大段输出）", False))
    assert out == "[✅ 执行成功] read_file\n", "成功时只打印成功，不打印完整输出"


@test
def terminal_reporter_skips_empty_message():
    reporter = new_terminal_reporter()

    out = capture(lambda: reporter.on_message(""))
    assert out == "", "空内容不打印"

    out = capture(lambda: reporter.on_message("这是模型的回答。"))
    assert out == "\n🤖 Agent 回复:\n这是模型的回答。\n\n", repr(out)


# ----------------------------------------------------------------------
# 2. run_terminal 对话循环
# ----------------------------------------------------------------------
def run_with_inputs(inputs: list[str], engine: RecordingEngine) -> str:
    """用脚本化的 input() 跑一遍 run_terminal。"""
    it = iter(inputs)

    def fake_input(prompt: str = "") -> str:
        try:
            value = next(it)
        except StopIteration:
            raise EOFError from None
        print(f"{prompt}{value}")  # 把"用户输入"也打到输出里，方便观察
        return value

    def run():
        with patch("builtins.input", fake_input):
            run_terminal(engine)

    return capture(run)


@test
def run_terminal_answers_then_exits():
    engine = RecordingEngine()
    out = run_with_inputs(["帮我看一下 README.md", "exit"], engine)

    assert "💻 终端模式已启动" in out, "启动后要打印终端模式提示"
    assert len(engine.calls) == 1, f"应该只问一次，实际 {len(engine.calls)} 次"
    prompt, reporter = engine.calls[0]
    assert prompt == "帮我看一下 README.md"
    assert isinstance(reporter, Reporter) and isinstance(reporter, TerminalReporter)
    assert "👋" in out, "exit 之后要退出循环"


@test
def run_terminal_skips_blank_input_and_accepts_quit():
    engine = RecordingEngine()
    out = run_with_inputs(["", "   ", "真正的问题", "quit"], engine)

    assert len(engine.calls) == 1, f"空输入应该被跳过，实际调用了 {len(engine.calls)} 次"
    assert engine.calls[0][0] == "真正的问题", "输入要 strip 后再交给引擎"
    assert "👋" in out, "quit 也要能退出"


@test
def run_terminal_stops_on_eof():
    engine = RecordingEngine()
    out = run_with_inputs([], engine)  # 第一次 input 就 EOF

    assert engine.calls == [], "EOF 之后不应该再调用引擎"
    assert "👋" in out


@test
def run_terminal_survives_engine_crash():
    engine = RecordingEngine(exc=RuntimeError("模型调用失败"))
    out = run_with_inputs(["第一个问题", "第二个问题", "exit"], engine)

    assert "❌ Agent 运行崩溃: 模型调用失败" in out, "引擎崩溃时要打印错误"
    assert len(engine.calls) == 2, "崩溃一次之后还要能继续问下一个问题"
    assert engine.calls[1][0] == "第二个问题"


# ----------------------------------------------------------------------
# 3. RUN_MODE 与终端模式下的汇报时机
# ----------------------------------------------------------------------
@test
def run_mode_is_terminal():
    assert RUN_MODE == "terminal", f'任务二要求 RUN_MODE = "terminal"，现在是 {RUN_MODE!r}'


class ScriptedProvider(LLMProvider):
    def __init__(self, script: list[ActionResp]):
        self.script = list(script)

    def chat(self, messages: list[Message], tools: list[dict] | None = None) -> ActionResp:
        return self.script.pop(0)


class RecordingReporter(Reporter):
    def __init__(self):
        self.events: list[tuple] = []

    def on_thinking(self):
        self.events.append(("thinking",))

    def on_tool_call(self, tool_name: str, args: str):
        self.events.append(("tool_call", tool_name))

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        self.events.append(("tool_result", tool_name, is_error))

    def on_message(self, content: str):
        self.events.append(("message", content))


@test
def engine_reports_all_moments_in_terminal_mode():
    workspace = ROOT / ".tmp" / "test-workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "README.md").write_text("终端模式验证用的说明文件。\n", encoding="utf-8")

    provider = ScriptedProvider(
        [
            ActionResp(
                content="我先读一下 README.md。",
                tool_calls=[ToolCall(id="c1", name="read_file", arguments='{"path": "README.md"}')],
            ),
            ActionResp(content="README.md 里只有一句话：终端模式验证用的说明文件。"),
        ]
    )
    # 关闭慢思考：终端模式默认配置
    engine = AgentEngine(provider, build_default_registry(workspace), str(workspace), False)
    reporter = RecordingReporter()
    engine.run("读一下 README.md", reporter)

    assert [e[0] for e in reporter.events] == [
        "message",
        "tool_call",
        "tool_result",
        "message",
    ], f"终端模式的汇报时机不对: {reporter.events}"
    assert reporter.events[2] == ("tool_result", "read_file", False)


# ----------------------------------------------------------------------
# 运行
# ----------------------------------------------------------------------
def main() -> int:
    print("=" * 72)
    print("离线验证：终端模式（不调用大模型 / 不消耗 token）")
    print("=" * 72)

    passed, failed = 0, 0
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print(f"❌ {fn.__name__}\n   {exc}")
        except Exception:
            failed += 1
            print(f"❌ {fn.__name__} 抛出意外异常：")
            traceback.print_exc()
        else:
            passed += 1
            print(f"✅ {fn.__name__}")

    print("-" * 72)
    print(f"通过 {passed} 项，失败 {failed} 项，共 {passed + failed} 项")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())