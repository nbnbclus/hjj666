"""py-tiny-claw 启动入口：装配引擎 + 选择运行模式。

    python cmd/claw/main.py

运行模式由下面的 RUN_MODE 决定，两种模式共用同一个引擎，只换汇报员：
    "terminal" —— 问题来自终端输入，汇报打印到终端（TerminalReporter）
    "feishu"   —— 问题来自飞书消息，汇报发回飞书聊天窗口（FeishuReporter）
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# 让 `python cmd/claw/main.py` 这种"直接运行脚本"的方式也能 import 到 internal.*
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from internal.engine.loop import AgentEngine  # noqa: E402
from internal.engine.terminal_reporter import new_terminal_reporter  # noqa: E402
from internal.feishu.bot import FeishuBot  # noqa: E402
from internal.provider.openai import DeepSeekProvider  # noqa: E402
from internal.tools import build_default_registry  # noqa: E402

# 运行模式：
#   "feishu"   —— 启动飞书机器人，在飞书里对话（需要 FEISHU_APP_ID / FEISHU_APP_SECRET）
#   "terminal" —— 不连飞书，直接在终端里输入问题，过程用 TerminalReporter 打印
RUN_MODE = "terminal"


def run_terminal(eng: AgentEngine):
    """终端对话模式：循环读取输入，每句话跑一次引擎，输入 exit 退出。"""
    # 1. 创建终端汇报员
    reporter = new_terminal_reporter()

    # 2. 打印启动提示
    print("💻 终端模式已启动，输入你的问题（输入 exit 退出）")

    # 3. 对话循环
    while True:
        try:
            prompt = input("\n👤 你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 再见。")
            break

        if prompt == "exit" or prompt == "quit":
            print("👋 再见。")
            break
        if prompt == "":
            continue

        # 4. 同一个引擎，换了一个汇报员
        try:
            eng.run(prompt, reporter)
        except KeyboardInterrupt:
            print("\n⏹️ 已中断本轮任务。")
        except Exception as e:
            # 兜底：一次失败不能把整个对话循环打断
            print(f"❌ Agent 运行崩溃: {e}")


def run_feishu(eng: AgentEngine):
    """飞书模式：建立长连接一直听消息，每条消息由 FeishuBot 开新线程跑引擎。"""
    bot = FeishuBot(eng)
    try:
        bot.start()
    except KeyboardInterrupt:
        print("\n👋 已断开飞书长连接。")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # 密钥只从环境变量读，绝不写进代码
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        print("❌ 未找到环境变量 DEEPSEEK_API_KEY，无法调用模型。")
        print('   Windows PowerShell: $env:DEEPSEEK_API_KEY="你的API Key"')
        print('   macOS / Linux:      export DEEPSEEK_API_KEY="你的API Key"')
        sys.exit(1)

    # 工作区：所有文件 / 命令工具的沙箱边界
    work_dir = PROJECT_ROOT / "workspace"
    work_dir.mkdir(parents=True, exist_ok=True)

    llm_provider = DeepSeekProvider(api_key=api_key)
    registry = build_default_registry(work_dir)  # 挂载四大原语工具

    # 关闭慢思考（enable_thinking=False）以节省 token
    eng = AgentEngine(llm_provider, registry, str(work_dir), False)

    if RUN_MODE == "terminal":
        run_terminal(eng)
    else:
        run_feishu(eng)


if __name__ == "__main__":
    main()