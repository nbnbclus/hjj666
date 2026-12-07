# py-tiny-claw

> 课程「AI 智能体开发基础」实验作业 —— **飞书集成**（Reporter 汇报接口与飞书机器人）与 **终端模式**（TerminalReporter）。
>
> 一个"小而完整"的 Agent 引擎：**Provider** 调模型、**Engine** 跑循环、**Tools** 动手干活、**Reporter** 决定汇报发到哪里。
>
> 代码仓库：**https://github.com/nbnbclus/hjj666**

---

## 一、这个项目在讲什么

前 8 章的 py-tiny-claw 只会 `print`：结果只出现在运行程序的那台电脑上。本作业把它拆成三个角色，解决"活儿在哪干"和"汇报发到哪"分开的问题：

| 角色 | 负责 | 文件 |
|------|------|------|
| `FeishuBot` | 收：收到飞书消息，取出文字和 `chat_id`，开新线程交给引擎 | `internal/feishu/bot.py` |
| `AgentEngine` | 干：调模型、执行工具，在关键时刻通知汇报员 | `internal/engine/loop.py` |
| `Reporter` | 汇报接口（岗位说明书，规定 4 个方法） | `internal/engine/reporter.py` |
| `FeishuReporter` | 发：把运行过程发回飞书聊天窗口 | `internal/feishu/bot.py` |
| `TerminalReporter` | 发：把运行过程打印到终端 | `internal/engine/terminal_reporter.py` |

关键点：**换一个汇报员，就换一种用法，引擎一行都不用改。**

```
                 ┌──> FeishuReporter   ──send_msg──> 飞书聊天窗口
引擎（一行不改）──┤
                 └──> TerminalReporter ──print─────> 终端
```

## 二、目录结构

```text
py-tiny-claw/
├── .gitignore                  # 已忽略 .env、.deps/、workspace/ 运行期文件等
├── .env.example                # 环境变量模板（真实值不要提交）
├── requirements.txt            # openai + lark-oapi
├── README.md
├── test_feishu.py              # 离线验证：Reporter / FeishuReporter / 引擎汇报时机 / FeishuBot 收消息
├── test_terminal.py            # 离线验证：TerminalReporter / run_terminal 对话循环
├── demo_terminal_offline.py    # 端到端演示（不需要 API Key，不消耗 token）
├── cmd/
│   └── claw/
│       └── main.py             # 装配引擎 + RUN_MODE 切换终端/飞书模式
├── internal/
│   ├── engine/
│   │   ├── reporter.py         # 任务一：Reporter 抽象类（4 个抽象方法）
│   │   ├── loop.py             # 任务二：引擎 + 4 个汇报时机
│   │   └── terminal_reporter.py# 终端模式任务一：TerminalReporter
│   ├── feishu/
│   │   └── bot.py              # 任务三：FeishuBot 收 + FeishuReporter 发
│   ├── provider/
│   │   ├── interface.py        # LLMProvider 抽象
│   │   └── openai.py           # DeepSeek（OpenAI 兼容接口）
│   ├── schema/
│   │   └── message.py          # Message / ToolCall / ActionResp / ToolResult
│   └── tools/                  # 实验四的四大原语工具
│       ├── base.py             # Tool 基类 + 工作区沙箱
│       ├── read_file.py
│       ├── write_file.py
│       ├── edit_file.py
│       ├── bash.py
│       └── registry.py         # 工具注册表：tool_call -> 真正的函数调用
├── docs/
│   ├── 实验报告-飞书集成.md      # 已填写的完整实验报告
│   └── 实验报告-Terminal终端模式.md
└── workspace/
    └── README.md               # 工作区示例文件（Agent 的实验对象）
```

## 三、环境准备

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置密钥（只放环境变量，不要写进代码）
# Windows PowerShell
$env:DEEPSEEK_API_KEY="你的API Key"
$env:FEISHU_APP_ID="你的App ID"          # 只有飞书模式需要
$env:FEISHU_APP_SECRET="你的App Secret"  # 只有飞书模式需要

# macOS / Linux
export DEEPSEEK_API_KEY="你的API Key"
```

> 终端模式**不需要**飞书的 App ID / App Secret，只要 `DEEPSEEK_API_KEY`。

## 四、怎么跑

### 1. 离线验证（不调用大模型、不消耗 token）

```bash
python test_feishu.py     # 6 项
python test_terminal.py   # 10 项
```

两个脚本都不联网：用 `ScriptedProvider` 冒充大模型、用 `FakeClient` 冒充飞书客户端，验证的是**我们写的代码**的行为。

### 2. 终端模式

把 `cmd/claw/main.py` 顶部的开关设为 `"terminal"`（默认已经是），然后：

```bash
python cmd/claw/main.py
```

```text
💻 终端模式已启动，输入你的问题（输入 exit 退出）

👤 你: 帮我看一下当前工作目录下的 README.md 里面写了什么？
...
👤 你: exit
```

### 3. 飞书模式

把开关改成 `"feishu"`，配好 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`，然后：

```bash
python cmd/claw/main.py
# 🚀 py-tiny-claw-all 飞书机器人已启动，正在通过长连接接收事件...
```

再到飞书开放平台「事件与回调」订阅「接收消息」并发布版本，就可以私聊机器人了。

### 4. 不需要 API Key 的端到端演示

```bash
python demo_terminal_offline.py
```

用脚本化的假模型驱动**真实的** `run_terminal` + `AgentEngine` + 四大工具 + `TerminalReporter`，完整走一遍终端链路。

## 五、四个汇报时机

```text
慢思考（可选）──> 调用模型得到回答 ──> 执行工具（可能有多个）──> 下一轮
   │                   │                 │            │
on_thinking()     on_message()     on_tool_call()  on_tool_result()
                                    （执行前）       （执行后）
```

| 方法 | 何时触发 | 终端打印 | 飞书发送 |
|------|----------|----------|----------|
| `on_thinking()` | 慢思考阶段开始 | `[🤔 思考中] 模型正在推理...` | `🤔 模型正在慢思考 (Thinking)...` |
| `on_tool_call()` | 工具即将执行 | 工具名 + 参数（换行转义、超 150 字截断） | `🛠️ 正在执行工具: xxx` + 参数 |
| `on_tool_result()` | 工具执行完毕 | 成功一行 / 失败带错误内容 | 成功只发一句，失败带错误 |
| `on_message()` | 模型给出文字 | `🤖 Agent 回复: xxx` | 原样转发 |

## 六、安全约定

- 所有密钥只从**环境变量**读取，代码里没有硬编码；
- `.env`、`.deps/`、`workspace/` 的运行期文件都在 `.gitignore` 里，不会被提交；
- 工具被限制在 `workspace/` 目录内，`../` 这类越界路径会被拒绝；
- 飞书 `App Secret`、DeepSeek Key 都不要贴到群里或提交到仓库。

## 七、实验报告

- [`docs/实验报告-飞书集成.md`](docs/实验报告-飞书集成.md)
- [`docs/实验报告-Terminal终端模式.md`](docs/实验报告-Terminal终端模式.md)

报告里包含实验记录（离线验证输出、终端对话记录）、思考题解答与已知问题说明。