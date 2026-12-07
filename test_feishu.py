"""离线验证脚本（飞书集成）—— 不调用大模型、不连接飞书、不消耗 token。

覆盖的内容：
1. `Reporter` 抽象类：4 个方法缺一不可，子类漏实现就无法实例化
2. `FeishuReporter`：4 个 on_xxx 各自往飞书发什么文字
3. 引擎在 4 个关键时刻通知汇报员；工具输出超过 200 字会被截断再汇报
4. `FeishuBot.on_message_receive`：取出文字、去掉 @ 标记、忽略非文本、开新线程
5. `handle_agent_run`：引擎崩溃时把错误也发到飞书

运行：
    python test_feishu.py
"""

from __future__ import annotations

import io
import json
import logging
import os
import sys
import threading
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from internal.engine.loop import AgentEngine
from internal.engine.reporter import Reporter
from internal.feishu.bot import FeishuBot, FeishuReporter
from internal.provider.interface import LLMProvider
from internal.schema.message import ActionResp, Message, ToolCall
from internal.tools import build_default_registry

TESTS: list = []


def test(fn):
    TESTS.append(fn)
    return fn


# ----------------------------------------------------------------------
# 测试替身（Fake）
# ----------------------------------------------------------------------
class FakeResponse:
    code = 0
    msg = "ok"

    def success(self) -> bool:
        return True


class FakeMessageAPI:
    """模拟 client.im.v1.message，只记录"发了什么"。"""

    def __init__(self, sink: list[dict]):
        self.sink = sink

    def create(self, request):
        body = request.request_body
        self.sink.append(
            {
                "receive_id": body.receive_id,
                "msg_type": body.msg_type,
                "text": json.loads(body.content)["text"],
            }
        )
        return FakeResponse()


class FakeClient:
    def __init__(self, sink: list[dict]):
        self.im = SimpleNamespace(v1=SimpleNamespace(message=FakeMessageAPI(sink)))


class RecordingReporter(Reporter):
    """把收到的每一次通知记下来，方便断言顺序。"""

    def __init__(self):
        self.events: list[tuple] = []

    def on_thinking(self):
        self.events.append(("thinking",))

    def on_tool_call(self, tool_name: str, args: str):
        self.events.append(("tool_call", tool_name, args))

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        self.events.append(("tool_result", tool_name, is_error, result))

    def on_message(self, content: str):
        self.events.append(("message", content))


class ScriptedProvider(LLMProvider):
    """按脚本返回，代替真实大模型。"""

    def __init__(self, script: list[ActionResp]):
        self.script = list(script)
        self.calls = 0

    def chat(self, messages: list[Message], tools: list[dict] | None = None) -> ActionResp:
        self.calls += 1
        return self.script.pop(0)


class FakeEngine:
    """假的引擎：只记录"被要求处理哪句话、用了哪个汇报员"。"""

    def __init__(self):
        self.calls: list[tuple[str, object]] = []
        self.done = threading.Event()
        self.exc: Exception | None = None

    def run(self, prompt: str, reporter=None):
        self.calls.append((prompt, reporter))
        self.thread_name = threading.current_thread().name
        self.done.set()
        if self.exc is not None:
            raise self.exc


def make_text_event(text: str, chat_id: str = "oc_chat_1", message_type: str = "text"):
    """造一个飞书"收到消息"事件。"""
    return SimpleNamespace(
        event=SimpleNamespace(
            message=SimpleNamespace(
                message_type=message_type,
                content=json.dumps({"text": text}, ensure_ascii=False),
                chat_id=chat_id,
            )
        )
    )


# ----------------------------------------------------------------------
# 1. Reporter 抽象类
# ----------------------------------------------------------------------
@test
def reporter_abstract_class_enforces_four_methods():
    expected = {"on_thinking", "on_tool_call", "on_tool_result", "on_message"}
    assert set(Reporter.__abstractmethods__) == expected, (
        f"Reporter 应该规定 4 个抽象方法，实际是 {sorted(Reporter.__abstractmethods__)}"
    )

    try:
        Reporter()  # type: ignore[abstract]
    except TypeError:
        pass
    else:
        raise AssertionError("Reporter 是抽象类，不应该能被直接实例化")

    class Incomplete(Reporter):  # 只实现 1 个方法
        def on_thinking(self):
            ...

    try:
        Incomplete()  # type: ignore[abstract]
    except TypeError:
        pass
    else:
        raise AssertionError("子类少实现抽象方法时不应该能实例化")


# ----------------------------------------------------------------------
# 2. FeishuReporter：4 个方法发什么
# ----------------------------------------------------------------------
@test
def feishu_reporter_sends_expected_text():
    sink: list[dict] = []
    reporter = FeishuReporter(client=FakeClient(sink), chat_id="oc_demo_chat")

    reporter.on_thinking()
    reporter.on_tool_call("bash", '{"command": "ipconfig"}')
    reporter.on_tool_result("bash", "boom!", True)
    reporter.on_tool_result("bash", "（这里有 200 字输出）", False)
    reporter.on_message("README.md 里写的是项目简介。")

    assert [m["receive_id"] for m in sink] == ["oc_demo_chat"] * 5, "每条消息都要发回同一个 chat_id"
    assert all(m["msg_type"] == "text" for m in sink), "飞书文本消息的 msg_type 必须是 text"

    texts = [m["text"] for m in sink]
    assert texts[0] == "🤔 模型正在慢思考 (Thinking)...", texts[0]
    assert texts[1] == '🛠️ 正在执行工具: bash\n参数: {"command": "ipconfig"}', texts[1]
    assert texts[2] == "⚠️ 执行报错 (bash): \nboom!", texts[2]
    assert texts[3] == "✅ 执行成功 (bash)", "成功时只发一句成功，不发完整输出"
    assert texts[4] == "README.md 里写的是项目简介。", "on_message 要原样转发模型回答"


# ----------------------------------------------------------------------
# 3. 引擎在 4 个关键时刻通知汇报员（含 200 字截断）
# ----------------------------------------------------------------------
@test
def engine_notifies_reporter_at_four_moments():
    workspace = ROOT / ".tmp" / "test-workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    long_text = "这是一段很长的文件内容，用来验证引擎在汇报前会把工具输出截断到 200 字左右。" * 8
    (workspace / "README.md").write_text(long_text, encoding="utf-8")

    provider = ScriptedProvider(
        [
            # Phase 1 慢思考：只规划，不动手
            ActionResp(content="计划：先读 README.md，再总结。"),
            # Phase 2 行动：决定调用 read_file
            ActionResp(
                content="我先读一下工作区里的 README.md。",
                tool_calls=[ToolCall(id="call_1", name="read_file", arguments='{"path": "README.md"}')],
            ),
            # 下一轮（慢思考仍然开启）：再规划一次
            ActionResp(content="计划：观察结果已经足够，直接回答用户。"),
            # 下一轮：信息够了，直接回答
            ActionResp(content="README.md 写的是关于项目结构的说明。"),
        ]
    )
    engine = AgentEngine(provider, build_default_registry(workspace), str(workspace), enable_thinking=True)
    reporter = RecordingReporter()

    buf = io.StringIO()
    with redirect_stdout(buf):
        engine.run("帮我看一下当前工作目录下的 README.md 里面写了什么？", reporter)

    kinds = [e[0] for e in reporter.events]
    assert kinds[0] == "thinking", f"慢思考阶段应先收到 on_thinking，实际 {kinds}"
    assert kinds.count("message") == 2, f"应该收到 2 次 on_message（行动说明 + 最终回答），实际 {kinds}"
    assert ("tool_call", "read_file", '{"path": "README.md"}') in reporter.events, reporter.events
    assert "tool_result" in kinds, "工具执行完必须收到 on_tool_result"

    _, tool_name, is_error, result = next(e for e in reporter.events if e[0] == "tool_result")
    assert tool_name == "read_file" and is_error is False
    assert result.endswith("... (已截断)"), "超过 200 字的工具输出要截断后再汇报"
    assert len(result) <= 200 + len("... (已截断)"), f"截断后仍然太长: {len(result)}"
    assert provider.calls == 4, f"应该调用模型 4 次（规划/行动/规划/回答），实际 {provider.calls}"


# ----------------------------------------------------------------------
# 4. FeishuBot：收消息
# ----------------------------------------------------------------------
def _new_bot(engine) -> FeishuBot:
    os.environ.setdefault("FEISHU_APP_ID", "cli_offline_test")
    os.environ.setdefault("FEISHU_APP_SECRET", "offline_test_secret")
    return FeishuBot(engine)


@test
def bot_strips_at_mention_and_runs_engine_in_new_thread():
    engine = FakeEngine()
    bot = _new_bot(engine)

    bot.on_message_receive(make_text_event("@_user_1 帮我看一下当前工作目录下的 README.md 里面写了什么？"))

    assert engine.done.wait(3), "新线程里的引擎没有被调用"
    assert engine.thread_name != threading.main_thread().name, "引擎必须在后台新线程里跑，不能阻塞事件回调"
    prompt, reporter = engine.calls[0]
    assert prompt == "帮我看一下当前工作目录下的 README.md 里面写了什么？", f"@ 标记没去干净: {prompt!r}"
    assert isinstance(reporter, FeishuReporter), "应该把 FeishuReporter 交给引擎"
    assert reporter.chat_id == "oc_chat_1", "汇报员必须记住消息来自哪个聊天窗口"


@test
def bot_ignores_non_text_and_empty_messages():
    engine = FakeEngine()
    bot = _new_bot(engine)

    bot.on_message_receive(make_text_event("", message_type="image"))
    bot.on_message_receive(make_text_event("@_user_1   "))
    assert engine.calls == [], "非文本消息和空文本不应该交给引擎"


@test
def bot_sends_error_to_feishu_when_engine_crashes():
    engine = FakeEngine()
    engine.exc = RuntimeError("模型额度用完了")
    bot = _new_bot(engine)

    sink: list[dict] = []
    bot.client = FakeClient(sink)  # 换成假客户端，避免真的请求飞书
    bot.handle_agent_run("oc_chat_9", "随便问一句")

    assert sink, "引擎崩溃时也要往飞书发一条消息"
    assert sink[-1]["text"] == "❌ Agent 运行崩溃: 模型额度用完了", sink[-1]["text"]
    assert sink[-1]["receive_id"] == "oc_chat_9"


# ----------------------------------------------------------------------
# 运行
# ----------------------------------------------------------------------
def main() -> int:
    # 测试里会故意制造一次"引擎崩溃"，把飞书模块的日志关掉，避免刷屏
    logging.getLogger("feishu").setLevel(logging.CRITICAL)

    print("=" * 72)
    print("离线验证：飞书集成（不调用大模型 / 不连接飞书 / 不消耗 token）")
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