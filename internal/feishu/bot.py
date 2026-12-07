"""飞书集成：FeishuBot 负责"收"，FeishuReporter 负责"发"。

一条消息的旅程：

    用户在飞书发消息
        ──> FeishuBot 收消息（取出文字、去掉 @ 标记、记下 chat_id）
        ──开新线程──> 引擎干活（loop.py，一行不用改）
        ──关键时刻通知 on_xxx──> FeishuReporter 按 chat_id 发回同一个聊天窗口
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading

import lark_oapi as lark
from lark_oapi.api.im.v1 import (
    CreateMessageRequest,
    CreateMessageRequestBody,
    P2ImMessageReceiveV1,
)

from internal.engine.reporter import Reporter

log = logging.getLogger("feishu")


class FeishuBot:
    """收：收到飞书消息，交给引擎。"""

    def __init__(self, engine):
        self.engine = engine

        self.app_id = os.environ.get("FEISHU_APP_ID", "").strip()
        self.app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
        if not self.app_id or not self.app_secret:
            raise RuntimeError(
                "缺少环境变量 FEISHU_APP_ID / FEISHU_APP_SECRET。\n"
                'Windows PowerShell: $env:FEISHU_APP_ID="cli_xxx"; $env:FEISHU_APP_SECRET="xxx"\n'
                "macOS / Linux:      export FEISHU_APP_ID=...; export FEISHU_APP_SECRET=..."
            )

        self.client = (
            lark.Client.builder()
            .app_id(self.app_id)
            .app_secret(self.app_secret)
            # 只接收 WARNING 及以上日志，避免 SDK 刷屏
            .log_level(lark.LogLevel.WARNING)
            .build()
        )
        self.dispatcher = self.get_event_dispatcher()

    # ------------------------------------------------------------------
    # 收
    # ------------------------------------------------------------------
    def get_event_dispatcher(self) -> lark.EventDispatcherHandler:
        """注册"接收消息"事件，返回事件分发器。"""

        def on_message_receive(event: P2ImMessageReceiveV1) -> None:
            """每当有人给机器人发消息（私聊或群里 @ 它），SDK 就会调用这个函数。"""
            message = event.event.message

            # 1. 只处理文本消息，图片 / 文件等直接忽略
            if message.message_type != "text":
                log.info("[Feishu] 忽略非文本消息: %s", message.message_type)
                return

            # 2. 飞书发来的 content 是一段 JSON 字符串，取出里面的 text
            try:
                text = json.loads(message.content or "{}").get("text", "")
            except json.JSONDecodeError:
                log.warning("[Feishu] 消息内容不是合法 JSON，已忽略: %r", message.content)
                return

            # 3. 群里 @机器人 会在文字里留下 @_user_1 这样的标记，去掉
            text = re.sub(r"@_user_\d+", "", text).strip()

            # 4. 记下 chat_id：消息来自哪个聊天窗口，回消息时要发回这里
            chat_id = message.chat_id

            if not text:
                log.info("[Feishu] 收到空文本消息，已忽略。")
                return

            log.info("[Feishu] 收到消息 (chat_id=%s): %s", chat_id, text)

            # 5. 开一个新线程在后台运行 Agent：
            #    - 不阻塞飞书事件回调，否则第二条消息要等第一条跑完才被处理；
            #    - 每条消息一个独立线程 -> 一个独立对话，互不串台。
            threading.Thread(
                target=self.handle_agent_run,
                args=(chat_id, text),
                daemon=True,
            ).start()

        # 存一份引用，方便离线测试直接调用（不启动长连接也能验证收消息逻辑）
        self.on_message_receive = on_message_receive

        return (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_im_message_receive_v1(on_message_receive)
            .build()
        )

    # ------------------------------------------------------------------
    # 干（在新线程里）
    # ------------------------------------------------------------------
    def handle_agent_run(self, chat_id: str, prompt: str):
        """运行在新线程里，是真正干活的地方。"""
        # 1. 每条消息新建一个飞书汇报员，告诉它发回哪个聊天窗口
        reporter = FeishuReporter(client=self.client, chat_id=chat_id)

        try:
            # 2. 把汇报员交给引擎（同一个引擎，换了一个汇报员）
            self.engine.run(prompt, reporter)
        except Exception as e:  # 3. 兜底：出错也要让飞书那边看到
            log.exception("[Feishu] Agent 运行崩溃")
            reporter.send_msg(f"❌ Agent 运行崩溃: {e}")

    # ------------------------------------------------------------------
    # 启动长连接
    # ------------------------------------------------------------------
    def start(self):
        """用长连接连上飞书：由程序主动连飞书，普通电脑也能跑，不需要公网地址。"""
        log.info("🚀 py-tiny-claw-all 飞书机器人已启动，正在通过长连接接收事件...")
        ws_client = lark.ws.Client(
            self.app_id,
            self.app_secret,
            event_handler=self.dispatcher,
            log_level=lark.LogLevel.INFO,
        )
        ws_client.start()  # 阻塞在这里，一直听消息


class FeishuReporter(Reporter):
    """发：把引擎的运行内容发回飞书。

    每个 on_xxx 都是"把通知变成一句话，再调用 self.send_msg(...)"。
    """

    def __init__(self, client: lark.Client, chat_id: str):
        self.client = client
        self.chat_id = chat_id

    def send_msg(self, text: str):
        """把一段纯文字按 chat_id 发到飞书。"""
        if not text:
            return
        request = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(self.chat_id)
                .msg_type("text")
                .content(json.dumps({"text": text}, ensure_ascii=False))
                .build()
            )
            .build()
        )
        response = self.client.im.v1.message.create(request)
        if not response.success():
            log.error(
                "[Feishu] 发送消息失败: code=%s msg=%s", response.code, response.msg
            )

    def on_thinking(self):
        self.send_msg("🤔 模型正在慢思考 (Thinking)...")

    def on_tool_call(self, tool_name: str, args: str):
        self.send_msg(f"🛠️ 正在执行工具: {tool_name}\n参数: {args}")

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        if is_error:
            self.send_msg(f"⚠️ 执行报错 ({tool_name}): \n{result}")
            return
        # 成功时只发一句"成功"，不发完整输出，避免刷屏
        self.send_msg(f"✅ 执行成功 ({tool_name})")

    def on_message(self, content: str):
        self.send_msg(content)