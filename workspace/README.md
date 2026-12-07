# py-tiny-claw 工作区 README

这是 Agent 的工作区（`workspace/`）里的一份示例说明文件。

## 项目简介

py-tiny-claw 是一个"小而完整"的 Agent 引擎，它由三部分组成：

- **Provider**：把消息发给大模型，拿回文字和工具调用；
- **Engine**：跑「思考 → 行动 → 观察」的循环，在关键时刻通知汇报员；
- **Reporter**：决定"汇报发到哪里"——飞书聊天窗口，还是终端。

## 为什么要有 Reporter

引擎不自己 `print`，也不自己调飞书接口。它只认 `Reporter` 规定的 4 个方法：

1. `on_thinking()` —— 模型开始慢思考
2. `on_tool_call(tool_name, args)` —— 即将执行工具
3. `on_tool_result(tool_name, result, is_error)` —— 工具执行完毕
4. `on_message(content)` —— 模型给出了一段给用户看的文字

所以换一个汇报员，就换一种用法，**引擎代码一行都不用改**。

## 运行模式

`cmd/claw/main.py` 顶部有一个开关：

```python
RUN_MODE = "terminal"   # 终端模式
# RUN_MODE = "feishu"   # 飞书模式
```

| RUN_MODE | 问题从哪里来 | 汇报发到哪里 |
|----------|--------------|--------------|
| `terminal` | 终端输入 | 终端 |
| `feishu` | 飞书消息 | 飞书聊天窗口 |

## 四大原语工具

| 工具 | 作用 |
|------|------|
| `read_file` | 读工作区里的文本文件（带行号） |
| `write_file` | 覆盖写入文件 |
| `edit_file` | 精确替换文件里的片段 |
| `bash` | 在工作区目录里执行一条命令 |

所有工具都被限制在 `workspace/` 目录内，越界路径会被拒绝。