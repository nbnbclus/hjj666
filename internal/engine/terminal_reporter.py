"""TerminalReporter：把引擎的关键事件打印到终端（实现 engine.Reporter 接口）。

和 FeishuReporter 的区别只在"发到哪"：一个 print，一个调用飞书 API。
引擎代码一行都不用改。
"""

from internal.engine.reporter import Reporter


class TerminalReporter(Reporter):
    """把引擎的关键事件打印到终端（实现 engine.Reporter 接口）。
    和 FeishuReporter 的区别只在"发到哪"：一个 print，一个调用飞书 API。"""

    def on_thinking(self):
        """引擎进入慢思考阶段 -> 打印"思考中"提示。"""
        print("\n[🤔 思考中] 模型正在推理...")

    def on_tool_call(self, tool_name: str, args: str):
        # ==================================================
        # 引擎即将执行工具 -> 打印工具名和参数
        # 1. 打印工具名：f"[🛠️ 调用工具] {tool_name}"
        # 2. 清理参数中的换行符，让参数在终端里保持一行显示：
        #    display_args = args.replace("\n", "\\n").replace("\r", "\\r")
        # 3. display_args 超过 150 个字符时（比如 write_file 写一整个文件），
        #    只保留前 150 个，并追加 "... (已截断)"
        # 4. 打印参数：f"    参数: {display_args}"（前面 4 个空格）
        # ==================================================
        print(f"[🛠️ 调用工具] {tool_name}")

        display_args = (args or "").replace("\n", "\\n").replace("\r", "\\r")
        if len(display_args) > 150:
            display_args = display_args[:150] + "... (已截断)"

        print(f"    参数: {display_args}")

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        # ==================================================
        # 工具执行完毕 -> 失败时打印错误内容；成功时只打印"成功"
        # 1. is_error 为 True：
        #    - 打印 f"[❌ 执行失败] {tool_name}"
        #    - result 不为空时，再打印 f"    错误: {result}"
        # 2. is_error 为 False：打印 f"[✅ 执行成功] {tool_name}"
        # ==================================================
        if is_error:
            print(f"[❌ 执行失败] {tool_name}")
            if result:
                print(f"    错误: {result}")
            return

        print(f"[✅ 执行成功] {tool_name}")

    def on_message(self, content: str):
        # ==================================================
        # 模型给出了文字回复 -> 打印出来
        # 1. content 为空字符串时直接 return，不打印
        # 2. 打印 f"\n🤖 Agent 回复:\n{content}\n"
        # ==================================================
        if content == "":
            return

        print(f"\n🤖 Agent 回复:\n{content}\n")


def new_terminal_reporter() -> TerminalReporter:
    return TerminalReporter()