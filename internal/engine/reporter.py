"""Reporter（汇报员）抽象类 —— 一份"岗位说明书"。

引擎在关键时刻不自己 print、也不自己调飞书接口，而是通知汇报员；
汇报发到哪里，由具体子类决定：

    FeishuReporter   -> 飞书聊天窗口
    TerminalReporter -> 终端

换一个汇报员就换一种用法，引擎（loop.py）一行都不用改。
"""

from abc import ABC, abstractmethod


class Reporter(ABC):
    """抽象基类只规定"要有哪些方法"，不写具体实现。
    子类必须把下面 4 个方法全部实现，否则无法实例化。"""

    @abstractmethod
    def on_thinking(self):
        """模型开始"慢思考"时调用（仅 enable_thinking=True 时触发）。
        用途：告诉用户"我在想，别着急"。"""
        ...

    @abstractmethod
    def on_tool_call(self, tool_name: str, args: str):
        """模型决定调用某个工具、即将执行之前调用。

        Args:
            tool_name: 工具名，如 "read_file"、"bash"
            args:      模型给出的参数，原始 JSON 字符串，如 '{"path": "a.txt"}'
        """
        ...

    @abstractmethod
    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        """工具执行完毕后调用。

        Args:
            tool_name: 工具名
            result:    工具输出（引擎已截断到 200 字左右）
            is_error:  工具是否执行失败
        """
        ...

    @abstractmethod
    def on_message(self, content: str):
        """模型输出了一段要给用户看的文字（中间说明或最终回答）时调用。"""
        ...