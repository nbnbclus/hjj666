"""AgentEngine：Agent 的主循环（思考 -> 行动 -> 观察，循环往复）。

本文件是"干活"的地方：调模型、执行工具、拼上下文。
它**不知道**汇报发到哪里 —— 所有对外输出都通过 Reporter 接口，
所以换汇报员（FeishuReporter / TerminalReporter）时，本文件一行都不用改。
"""

from __future__ import annotations

import concurrent.futures
import logging

from internal.engine.reporter import Reporter
from internal.provider.interface import LLMProvider
from internal.schema.message import ActionResp, Message, ToolCall
from internal.tools.registry import ToolRegistry

log = logging.getLogger("engine")

# 汇报给用户前，工具输出最多保留多少个字符（避免刷屏）
REPORT_OUTPUT_LIMIT = 200


def _one_line(text: str, limit: int = 120) -> str:
    """把多行文本压成一行，方便写日志。"""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[:limit] + "..."


class AgentEngine:
    """一个只会干活的引擎。"""

    def __init__(
        self,
        llm_provider: LLMProvider,
        registry: ToolRegistry,
        work_dir: str,
        enable_thinking: bool = False,
        max_turns: int = 12,
    ):
        self.provider = llm_provider
        self.registry = registry
        self.work_dir = work_dir
        self.enable_thinking = enable_thinking
        self.max_turns = max_turns
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return (
            "你是一个能在本机工作区里动手干活的智能体 py-tiny-claw。\n"
            f"你的工作区目录是：{self.work_dir}\n"
            "你可以使用 read_file / write_file / edit_file / bash 四个工具。\n"
            "工作方式要求：\n"
            "1. 先想清楚需要什么信息，再决定调用哪个工具；一次可以调用多个工具。\n"
            "2. 工具返回后仔细阅读观察结果，必要时再调用下一个工具。\n"
            "3. 信息足够了就用中文直接回答用户，不要编造没有读到的内容。\n"
            "4. 所有路径都相对工作区，不要访问工作区之外的目录。\n"
            "5. 回答要简洁，先给结论，再给关键细节。"
        )

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def run(self, user_prompt: str, reporter: Reporter | None = None) -> None:
        """跑一次完整任务。

        Args:
            user_prompt: 用户这一轮的问题。
            reporter:    汇报员；传 None 时引擎安静地干活（不汇报，方便测试）。
        """
        if not user_prompt or not user_prompt.strip():
            raise ValueError("user_prompt 不能为空")

        context_history: list[Message] = [
            Message(role="system", content=self.system_prompt),
            Message(role="user", content=user_prompt),
        ]
        log.info("[Engine] 收到任务: %s", _one_line(user_prompt, 160))

        for turn in range(1, self.max_turns + 1):
            log.info("[Engine][Turn %d/%d] 开始新一轮循环", turn, self.max_turns)

            # ============ Phase 1: 慢思考 Thinking ============
            if self.enable_thinking:
                if reporter is not None:
                    reporter.on_thinking()

                log.info("[Engine][Phase 1] 剥夺工具访问权，强制进入慢思考与规划阶段...")
                plan_resp = self.provider.chat(context_history, tools=None)
                if plan_resp.content and plan_resp.content.strip():
                    context_history.append(
                        Message(role="assistant", content=plan_resp.content)
                    )
                    log.info("[Engine][Phase 1] 规划完成: %s", _one_line(plan_resp.content))

            # ============ Phase 2: Reason 推理（带工具访问权） ============
            log.info("[Engine][Phase 2] 带工具访问权，等待模型给出行动方案...")
            action_resp: ActionResp = self.provider.chat(
                context_history, tools=self.registry.function_schemas()
            )
            context_history.append(
                Message(
                    role="assistant",
                    content=action_resp.content,
                    tool_calls=action_resp.tool_calls,
                )
            )

            if action_resp.content and action_resp.content.strip() and reporter is not None:
                reporter.on_message(action_resp.content)

            # ============ Phase 3: Action 执行判断 ============
            log.info(
                "[Engine][Phase 3] 模型请求 %d 个工具调用: %s",
                len(action_resp.tool_calls),
                ", ".join(c.name for c in action_resp.tool_calls) or "无",
            )
            if not action_resp.tool_calls:
                log.info("[Engine][Turn %d] 模型没有调用工具，任务结束。", turn)
                return

            # ============ Phase 4: 并行执行工具 + 收集观察 ============
            observation_msgs: list[Message | None] = [None] * len(action_resp.tool_calls)

            def run_tool(idx: int, call: ToolCall) -> None:
                log.info("  -> [Worker-%d] 🛠️ 开始执行: %s", idx, call.name)
                if reporter is not None:
                    reporter.on_tool_call(call.name, call.arguments)

                result = self.registry.execute(call)

                # 汇报用：截断到 200 字左右，避免飞书/终端被刷屏
                display_output = result.output or ""
                if len(display_output) > REPORT_OUTPUT_LIMIT:
                    display_output = (
                        display_output[:REPORT_OUTPUT_LIMIT] + "... (已截断)"
                    )
                if reporter is not None:
                    reporter.on_tool_result(call.name, display_output, result.is_error)

                log.info(
                    "  -> [Worker-%d] %s (原始输出 %d 字)",
                    idx,
                    "❌ 执行失败" if result.is_error else "✅ 执行完毕",
                    len(result.output or ""),
                )

                # 写进自己专属的格子（每个 Worker 只写自己的 idx，天然无锁）
                observation_msgs[idx] = Message(
                    role="tool",
                    content=result.output,
                    tool_call_id=call.id,
                    name=call.name,
                )

            workers = max(1, len(action_resp.tool_calls))
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(run_tool, idx, call)
                    for idx, call in enumerate(action_resp.tool_calls)
                ]
                for future in futures:
                    future.result()  # 有任何异常就地抛出，不吞掉

            for msg in observation_msgs:
                if msg is not None:
                    context_history.append(msg)

            log.info(
                "[Engine][Turn %d] 已收集 %d 条观察，进入下一轮。",
                turn,
                sum(1 for m in observation_msgs if m is not None),
            )

        log.warning("[Engine] 达到最大轮数 %d，强制结束本轮任务。", self.max_turns)
        if reporter is not None:
            reporter.on_message(
                f"⚠️ 已达到最大轮数（{self.max_turns}），我先停下来，你可以继续补充要求。"
            )