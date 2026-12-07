# AI 智能体开发基础 · 实验报告

> **课程名称：** AI 智能体开发基础
> **实验名称：** 终端模式：换个汇报员 TerminalReporter
> **建议时长：** 2 课时
> **姓名：** ______________　**学号：** ______________　**日期：** 2026-12-07
> **代码仓库：** 见文末「提交信息」

---

## 一、实验目的

1. 理解 **I/O 解耦**：引擎只认 `Reporter` 规定的 4 个方法，换一个汇报员就换一种用法，引擎代码一行不用改。
2. 能够按 `Reporter` 抽象类的 4 个方法实现 `TerminalReporter`，把引擎的运行过程打印到终端。
3. 掌握终端显示的处理：参数中的换行符转义成一行显示、参数超过 150 个字符时截断、空内容不打印。
4. 掌握 `run_terminal` 的对话循环：`input()` 读入问题、空输入跳过、`exit` / `quit` 退出、引擎出错时不中断程序。
5. 能用 `RUN_MODE` 在飞书模式和终端模式之间切换，并对比两种模式。

---

## 二、实验环境

| 项目 | 要求 | 本次实际环境 |
|------|------|--------------|
| 操作系统 | Windows 10/11、macOS 或 Linux | Windows 11（`E:\威海文旅\py-tiny-claw`） |
| Python 版本 | Python 3.10 及以上 | **Python 3.14.7** |
| 开发工具 | PyCharm 或 VS Code | VS Code |
| 主要依赖 | `openai`、`lark-oapi`（飞书集成实验已安装） | openai 3.16.2、lark-oapi 1.9.0 |
| 环境变量 | `DEEPSEEK_API_KEY`（终端模式不需要飞书 App ID / Secret） | 已配置 |
| 版本管理 | Git + GitHub | Git 2.55.0 + GitHub |
| MD 编辑器 | Typora / Obsidian / 其他 | 任意 Markdown 编辑器 |

### 环境搭建步骤

1. 在**飞书集成实验完成的代码**基础上继续（`reporter.py`、`loop.py`、`bot.py` 都已完成）。
2. 确认依赖已安装：

   ```bash
   pip install -r requirements.txt
   ```

3. 确认已配置 DeepSeek API Key（只配置在环境变量里，不要写进代码）：

   ```powershell
   $env:DEEPSEEK_API_KEY="你的API Key"
   ```

4. 确认项目中已经存在以下结构：

   ```text
   py-tiny-claw/
   ├── .gitignore
   ├── test_terminal.py                # 离线验证脚本（不消耗 token）
   ├── cmd/claw/main.py                # 任务二
   └── internal/
       ├── engine/
       │   ├── reporter.py             # 飞书集成实验已完成
       │   ├── terminal_reporter.py    # 任务一
       │   └── loop.py                 # 飞书集成实验已完成
       ├── feishu/bot.py               # 飞书集成实验已完成
       ├── provider/{interface.py, openai.py}
       ├── schema/message.py
       └── tools/                      # 实验四完成的四大原语工具
   ```

---

## 三、实验内容（题目背景）

飞书集成实验中，引擎不再自己 print，而是在关键时刻通知汇报员 `FeishuReporter`，由它把内容发到飞书。但每次调试都要开飞书，有点麻烦。能不能像以前一样，直接在终端里用？

可以。只要再写一个汇报员 `TerminalReporter`，按 `reporter.py` 这份「岗位说明书」实现同样的 4 个方法，只是把 `send_msg` 换成 `print`。**引擎一行都不用改。**

```text
                 ┌──> FeishuReporter   ──send_msg──> 飞书聊天窗口
引擎（一行不改）──┤
                 └──> TerminalReporter ──print─────> 终端
```

两种模式只差一个汇报员：

| RUN_MODE | 问题从哪里来 | 交给引擎的汇报员 | 汇报发到哪里 |
|----------|-------------|-----------------|-------------|
| `"feishu"` | 飞书消息 | `FeishuReporter` | 飞书聊天窗口 |
| `"terminal"` | 终端输入 | `TerminalReporter` | 终端 |

本实验分两部分：**离线验证**（用 `test_terminal.py` 测试 `TerminalReporter` 和 `run_terminal`，不调用大模型、不消耗 token）与**联网验证**（在终端里只问 1 个问题）。

---

## 四、任务实现

### 任务一：完成 `TerminalReporter`

文件：`internal/engine/terminal_reporter.py`

`on_thinking` 和 `new_terminal_reporter()` 已给出，另外 3 个方法按注释要求实现：

```python
from internal.engine.reporter import Reporter


class TerminalReporter(Reporter):
    """把引擎的关键事件打印到终端（实现 engine.Reporter 接口）。
    和 FeishuReporter 的区别只在"发到哪"：一个 print，一个调用飞书 API。"""

    def on_thinking(self):
        """引擎进入慢思考阶段 -> 打印"思考中"提示。"""
        print("\n[🤔 思考中] 模型正在推理...")

    def on_tool_call(self, tool_name: str, args: str):
        print(f"[🛠️ 调用工具] {tool_name}")

        display_args = (args or "").replace("\n", "\\n").replace("\r", "\\r")
        if len(display_args) > 150:
            display_args = display_args[:150] + "... (已截断)"

        print(f"    参数: {display_args}")

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        if is_error:
            print(f"[❌ 执行失败] {tool_name}")
            if result:
                print(f"    错误: {result}")
            return

        print(f"[✅ 执行成功] {tool_name}")

    def on_message(self, content: str):
        if content == "":
            return

        print(f"\n🤖 Agent 回复:\n{content}\n")


def new_terminal_reporter() -> TerminalReporter:
    return TerminalReporter()
```

**四个关键处理点：**

| 要求 | 实现 | 为什么 |
|------|------|--------|
| 换行符转义成一行 | `args.replace("\n", "\\n").replace("\r", "\\r")` | `write_file` 写整个文件时参数里必然有换行，不转义会把终端刷爆、把一条日志拆成几十行 |
| 超过 150 字截断 | `if len(display_args) > 150: display_args[:150] + "... (已截断)"` | 参数是原始 JSON 字符串，写大文件时会非常长；截断前 150 字足以看清「在操作哪个文件、什么工具」 |
| 错误才打印内容 | `is_error` 为真时打印 `result`；成功只打印一行 | 成功输出可能是几千字的文件内容，打印出来没有信息量；失败内容必须看到才能排查 |
| 空内容不打印 | `if content == "": return` | 模型有时只调用工具、不给文字，这时 `content` 是空字符串，打印出来就是一个空白的「🤖 Agent 回复:」 |

对照飞书集成实验中的 `FeishuReporter`，同一个方法 `on_message`：

```python
# FeishuReporter：发到飞书
def on_message(self, content: str):
    self.send_msg(content)

# TerminalReporter：打印到终端
def on_message(self, content: str):
    if content == "":
        return
    print(f"\n🤖 Agent 回复:\n{content}\n")
```

### 任务二：在 `main.py` 中加入终端模式

文件：`cmd/claw/main.py`

**TODO ①：** 文件开头新增导入，并把 `RUN_MODE` 改成 `"terminal"`：

```python
from internal.engine.terminal_reporter import new_terminal_reporter   # 文件开头新增这一行导入

# 运行模式：
#   "feishu"   —— 启动飞书机器人，在飞书里对话（需要 FEISHU_APP_ID / FEISHU_APP_SECRET）
#   "terminal" —— 不连飞书，直接在终端里输入问题，过程用 TerminalReporter 打印
RUN_MODE = "terminal"
```

**TODO ②：** 实现 `run_terminal()`：

```python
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
```

**TODO ③：** 按 `RUN_MODE` 分派：

```python
    eng = AgentEngine(llm_provider, registry, str(work_dir), False)   # 关闭慢思考，省 token

    if RUN_MODE == "terminal":
        run_terminal(eng)
    else:
        run_feishu(eng)
```

**为什么这样写：**

- `input()` 要包 `try/except (EOFError, KeyboardInterrupt)`：Ctrl+C 和管道输入结束都会在这里抛异常，不接住程序会崩；
- `prompt == ""` 用 `continue` 而不是 `break`：用户误敲回车不应该退出程序；
- `eng.run()` 外面再包一层 `except Exception`：模型超时、额度用尽这类错误只影响这一问，用户还能接着问下一句——这正是「引擎出错时不中断程序」的要求；
- `reporter` 在循环**外面**创建一次：终端汇报员是无状态的，整场对话共用一个即可（`FeishuReporter` 则必须每条消息新建，因为它绑定了 `chat_id`）。

### 任务三：终端对话（只问 1 个问题）

确认 `RUN_MODE = "terminal"`，`workspace/README.md` 已准备好，然后在 `py-tiny-claw` 目录下运行：

```bash
python cmd/claw/main.py
```

看到 `💻 终端模式已启动` 后，输入与飞书集成实验消息 1 相同的问题，等 Agent 回复后输入 `exit` 退出。

---

## 五、实验记录与结果

### 5.1 离线验证（已实际执行，全部通过）

命令：

```bash
python test_terminal.py
```

完整输出：

```text
========================================================================
离线验证：终端模式（不调用大模型 / 不消耗 token）
========================================================================
✅ terminal_reporter_escapes_newlines
✅ terminal_reporter_truncates_long_args_at_150
✅ terminal_reporter_reports_tool_result
✅ terminal_reporter_skips_empty_message
✅ run_terminal_answers_then_exits
✅ run_terminal_skips_empty_input_and_accepts_quit
✅ run_terminal_stops_on_eof
✅ run_terminal_survives_engine_crash
✅ run_mode_is_terminal
✅ engine_reports_all_moments_in_terminal_mode
------------------------------------------------------------------------
通过 10 项，失败 0 项，共 10 项
```

每一项验证了什么：

| 测试项 | 验证内容 |
|--------|----------|
| `terminal_reporter_escapes_newlines` | 参数里的 `\n` 被转义成字面 `\n`，整条参数只占一行（输出里恰好 2 个换行：工具名后 1 个、结尾 1 个） |
| `terminal_reporter_truncates_long_args_at_150` | 正好 150 字符**不**截断；300 字符截成前 150 + `... (已截断)` |
| `terminal_reporter_reports_tool_result` | 失败且 result 非空 → 两行；失败且 result 为空 → 只打印标题；成功 → 只打印一行 |
| `terminal_reporter_skips_empty_message` | `content == ""` 时一个字符都不打印；非空时格式为 `\n🤖 Agent 回复:\n...\n` |
| `run_terminal_answers_then_exits` | 打印启动提示；问一次就调用一次引擎，且传入的是 `TerminalReporter`；`exit` 后退出并打印 `👋` |
| `run_terminal_skips_empty_input_and_accepts_quit` | 空字符串 / 纯空格被跳过（引擎只被调用 1 次）；`quit` 也能退出；输入会 `strip()` |
| `run_terminal_stops_on_eof` | `input()` 抛 `EOFError` 后不再调用引擎，正常退出 |
| `run_terminal_survives_engine_crash` | 引擎抛异常时打印 `❌ Agent 运行崩溃: ...`，并且**还能继续问下一个问题**（引擎被调用 2 次） |
| `run_mode_is_terminal` | `main.RUN_MODE == "terminal"`（任务二 TODO ① 已改） |
| `engine_reports_all_moments_in_terminal_mode` | 终端模式下汇报顺序为 `message → tool_call → tool_result → message`（关闭慢思考时没有 `on_thinking`） |

### 5.2 任务三：真实终端对话记录（联网，真实 DeepSeek API）

**运行环境：** `RUN_MODE = "terminal"`，`enable_thinking = False`，模型 `deepseek-flash`（DeepSeek API），工作区 `workspace/README.md`（47 行）。

**输入：** `帮我看一下当前工作目录下的 README.md 里面写了什么？`　**随后输入：** `exit`

终端主要输出（stdout + 引擎日志 stderr 合并后的原始记录）：

```text
💻 终端模式已启动，输入你的问题（输入 exit 退出）

👤 你:
23:17:24 INFO    engine: [Engine] 收到任务: 帮我看一下当前工作目录下的 README.md 里面写了什么？
23:17:24 INFO    engine: [Engine][Turn 1/12] 开始新一轮循环
23:17:24 INFO    engine: [Engine][Phase 2] 带工具访问权，等待模型给出行动方案...
23:17:24 INFO    httpx2: HTTP Request: POST https://api.deepseek.com/chat/completions "HTTP/1.1 200 OK"

🤖 Agent 回复:
I'll read the README.md file in the workspace.

23:17:25 INFO    engine: [Engine][Phase 3] 模型请求 1 个工具调用: read_file
23:17:25 INFO    engine:   -> [Worker-0] 🛠️ 开始执行: read_file
[🛠️ 调用工具] read_file
    参数: {"path": "README.md"}
[✅ 执行成功] read_file
23:17:25 INFO    engine:   -> [Worker-0] ✅ 执行完毕 (原始输出 1269 字)
23:17:25 INFO    engine: [Engine][Turn 1] 已收集 1 条观察，进入下一轮。
23:17:25 INFO    engine: [Engine][Turn 2/12] 开始新一轮循环
23:17:25 INFO    engine: [Engine][Phase 2] 带工具访问权，等待模型给出行动方案...
23:17:25 INFO    httpx2: HTTP Request: POST https://api.deepseek.com/chat/completions "HTTP/1.1 200 OK"

🤖 Agent 回复:
README.md 共有 47 行，是一份关于 **py-tiny-claw 工作区**的介绍文档，主要内容如下：

**项目简介：** py-tiny-claw 由三部分组成：
- **Provider**：把消息发给大模型，并取回文字和工具调用；
- **Engine**：运行"思考 → 行动 → 观察"循环，在关键时刻通知汇报员；
- **Reporter**：决定把汇报发到飞书聊天窗口，还是终端。

**为什么要有 Reporter：** Engine 不自己 `print`，也不自己调用飞书接口，只依赖 Reporter 的 4 个方法：`on_thinking()`、`on_tool_call()`、`on_tool_result()`、`on_message()`。因此，只要更换汇报员（Reporter）的实现，就能更换汇报方式，无需修改 Engine 的代码。

**运行模式：** `cmd/claw/main.py` 顶部有一个 `RUN_MODE` 开关：
- `terminal`：问题从终端输入，汇报发到终端；
- `feishu`：问题从飞书消息来，汇报发到飞书聊天窗口。

**四大原语工具：** `read_file` 用于读取工作区里的文本文件（带行号），`write_file` 用于覆盖写入文件，`edit_file` 用于精确替换文件里的片段，`bash` 用于在工作区目录里执行一条命令。所有工具都被限制在 `workspace/` 内，越界路径会被拒绝。

整体来看，这是一份解释"引擎与汇报员的解耦设计"和"工具都限制在工作区"的示例说明。

23:17:27 INFO    engine: [Engine][Phase 3] 模型请求 0 个工具调用: 无
23:17:27 INFO    engine: [Engine][Turn 2] 模型没有调用工具，任务结束。

👤 你: 👋 再见。
```

**记录说明（如实标注）：**

1. 上面是**真实联网**记录：两次 `POST https://api.deepseek.com/chat/completions` 都返回 `HTTP/1.1 200 OK`，消耗真实 token，不是模拟。
2. 本次实验的输入是通过**管道（stdin）**喂给 `python cmd/claw/main.py` 的，终端不会回显管道里的内容，所以 `👤 你:` 后面是空的；手动敲键盘运行时，`👤 你: 帮我看一下……` 会正常显示在同一行。
3. 第一轮模型先输出了一句英文行动说明（`I'll read the README.md file in the workspace.`）才调用工具，这是模型自己的语言选择，不影响功能；正是这句让它触发了 `on_message`，所以能看到「先是一句回复、再是工具调用、最后是最终回答」的完整汇报序列。
4. 另一次真实运行（问「帮我用 bash 查一下当前机器的内网 IP 地址是多少？」）里，模型一轮并发调用了 `ipconfig` 和 `cd . && dir` 两个工具，终端里能看到两条 `[🛠️ 调用工具] bash` 与两条 `[✅ 执行成功] bash` 交错出现，说明多个工具是并行执行的。

---

## 六、思考与总结

### 第 1 题：和飞书集成实验中消息 1 的结果对比：同一个问题，两次的汇报分别出现在哪里？为了切换到终端模式，你改了哪些文件？

**（1）汇报出现在哪里**

同一个问题「帮我看一下当前工作目录下的 README.md 里面写了什么？」，两次走的是**同一条引擎流水线**（Phase 2 调模型 → Phase 3 调工具 → 观察 → 下一轮），唯一的差别是汇报员：

| 对比项 | 飞书模式（`RUN_MODE = "feishu"`） | 终端模式（`RUN_MODE = "terminal"`） |
|--------|-----------------------------------|-------------------------------------|
| 问题来自哪里 | 飞书私聊消息（`FeishuBot` 收，去掉 `@_user_x`） | 终端 `input()` 输入 |
| 汇报发到哪里 | 飞书**聊天窗口**（`FeishuReporter.send_msg` → `client.im.v1.message.create`，按 `chat_id` 发回原窗口） | 运行程序的**终端**（`TerminalReporter` 的 `print`） |
| 谁能看到 | 任何在飞书里能看到这个聊天的人（远程、多人可见） | 只有坐在运行程序这台电脑前的人 |
| 汇报的形态 | 4 条独立消息：行动说明 / 🛠️ 正在执行工具 / ✅ 执行成功 / 最终回答 | 连续打印在终端里，带工具名与参数，成功失败一行一色（✅ / ❌） |
| 工具输出 | 成功只发一句「✅ 执行成功」，错误才带内容 | 成功只打印一行，错误时额外打印 `错误: ...` |
| 是否需要飞书 App 凭据 | 需要（`FEISHU_APP_ID` / `FEISHU_APP_SECRET`），且要建长连接 | **不需要**，只要有 `DEEPSEEK_API_KEY` |
| 适合场景 | 真实协作、群聊里发起任务、远程使用 | 本地调试、快速验证、不想开飞书时 |

本质是同一句话：**「干活」的逻辑完全复用，只有「汇报」的出口换了。**

**（2）为了切换到终端模式，改了哪些文件**

只动了 **2 个文件**：

| 文件 | 改动类型 | 改了什么 |
|------|----------|----------|
| `internal/engine/terminal_reporter.py` | **新增** | 实现 `TerminalReporter` 的 4 个方法：`on_thinking` / `on_tool_call`（换行转义 + 150 字截断）/ `on_tool_result`（失败带错误内容）/ `on_message`（空内容不打印）；外加 `new_terminal_reporter()` 工厂 |
| `cmd/claw/main.py` | **修改** | ① 新增 `from internal.engine.terminal_reporter import new_terminal_reporter`；② `RUN_MODE` 从 `"feishu"` 改成 `"terminal"`；③ 新增 `run_terminal(eng)` 对话循环；④ `main()` 末尾按 `RUN_MODE` 分派 `run_terminal(eng)` / `run_feishu(eng)` |

**没有改的文件（这才是重点）：**

- `internal/engine/loop.py` —— **一行没改**。它只认 `Reporter` 接口的 4 个方法，根本不知道汇报最终去了飞书还是终端；
- `internal/engine/reporter.py` —— 没改，抽象类早已把「4 个方法」这份岗位说明书定死了；
- `internal/feishu/bot.py` —— 没改，飞书能力原样保留，随时可以把 `RUN_MODE` 切回 `"feishu"`。

这就是 I/O 解耦的价值：**扩展一个新出口（终端/钉钉/网页）是「加一个文件」，不是「改一遍引擎」。** 如果当初引擎里写的是 `print` 或 `client.im.v1.message.create`，今天就得改 `loop.py` 里每一个输出点，而且每加一个出口就再改一遍。

### 第 2 题：如果以后想把 py-tiny-claw 接入钉钉，需要新写哪些代码？`loop.py`、`reporter.py`、`terminal_reporter.py`、`bot.py` 中哪些文件不用改？

**（1）需要新写的代码**

钉钉和飞书一样，也是「一收一发」，所以照抄飞书的结构即可，**新增 1 个文件、改 1 个文件**：

| 要写的东西 | 放在哪 | 干什么 |
|------------|--------|--------|
| `DingTalkBot` | 新建 `internal/dingtalk/bot.py` | 收：接入钉钉的机器人回调 / Stream 模式，取出消息文字、去掉 @ 标记、记下会话标识（钉钉的 `conversationId` 或 `sessionWebhook`），然后 `threading.Thread(target=self.handle_agent_run, args=(conv_id, text), daemon=True).start()` |
| `DingTalkReporter` | 同一个文件 | 发：实现 `Reporter` 的 4 个方法，把 `self.send_msg(...)` 换成钉钉的发送接口。**因为钉钉 Stream 模式的回复地址是每条消息动态给的 `sessionWebhook`**，所以 `DingTalkReporter.__init__` 除了 client 还要记住这个 `sessionWebhook`（这是和飞书 `chat_id` 最大的不同） |
| `run_dingtalk(eng)` | `cmd/claw/main.py` | 启动钉钉机器人的长连接 / 注册回调 |
| `RUN_MODE` 增加 `"dingtalk"` 分支 | `cmd/claw/main.py` | `if RUN_MODE == "terminal" ... elif RUN_MODE == "feishu" ... else: run_dingtalk(eng)`（或改成字典分派） |
| 依赖 | `requirements.txt` | 加钉钉的 SDK（如 `dingtalk-stream`），或直接用官方 HTTP 接口 + `requests` |
| 环境变量 | 环境变量 / `.env.example` | 加 `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET`（或机器人 `appKey` / `appSecret`），仍然只从环境变量读 |

**（2）哪些文件不用改**

| 文件 | 要不要改 | 原因 |
|------|----------|------|
| `internal/engine/loop.py` | **不用改** | 引擎只调用 `Reporter` 的 4 个方法，不关心汇报去飞书、终端还是钉钉 |
| `internal/engine/reporter.py` | **不用改** | 抽象类定义的是「能力契约」，与具体平台无关；钉钉汇报员只是它的第 3 个子类 |
| `internal/engine/terminal_reporter.py` | **不用改** | 终端汇报员和钉钉互不影响，本地调试还能继续用 |
| `internal/feishu/bot.py` | **不用改** | 飞书集成保持原样，`RUN_MODE` 切回 `"feishu"` 即可用；钉钉是并列新增，不替换 |
| `internal/tools/*`、`provider/*`、`schema/*` | **不用改** | 工具、模型、消息结构都与「消息从哪个 IM 来」无关 |

**（3）需要额外注意的两点（钉钉与飞书的差异）**

1. **回复地址不是固定的 `chat_id`。** 飞书一个 `chat_id` 可以一直往同一个窗口发；钉钉 Stream 模式每条消息带一个有时效的 `sessionWebhook`，所以 `DingTalkReporter` 必须**每条消息 new 一个**，并把 `sessionWebhook` 传进去（这一点和 `FeishuReporter(client, chat_id)` 每条消息新建是同样的模式，只是参数名字变了）。
2. **消息去重（`msgId`）。** 钉钉在弱网时会重推事件，官方要求按 `msgId` 去重，否则同一个问题会被执行两次、产生两份 token 消耗。可以在 `DingTalkBot` 里放一个 `set` / LRU 缓存记录已处理的 `msgId`。

**一句话总结：** 接钉钉 = 新增 `internal/dingtalk/bot.py`（`DingTalkBot` + `DingTalkReporter`）+ 改 `cmd/claw/main.py` 的分派和配置；`loop.py`、`reporter.py`、`terminal_reporter.py`、`bot.py` **全部不用改**。这正是本实验想说明的：**引擎与汇报解耦之后，接一个新的 IM 平台是「加法」，不是「改法」。**

---

## 七、已知问题与说明

1. **第一轮出现英文中间说明。** 模型（`deepseek-flash`）第一轮用英文说了一句 "I'll read the README.md file in the workspace."，属模型自身的语言选择，不是代码问题；如需强制中文，可在 system prompt 中加强约束。
2. **参数截断到 150 字后可能看不到完整路径。** 这是「保持一行显示」的取舍：先看工具名和前 150 字判断意图，需要完整参数时可看引擎 INFO 日志里的「原始输出」或使用 `read_file` 复核。
3. **`test_terminal.py` 里的 `run_mode_is_terminal` 依赖 `main.py`。** 如果之后把 `RUN_MODE` 切回 `"feishu"` 做飞书实验，这一项会按预期失败——它就是在检查 TODO ① 有没有改。
4. **实验记录里的输入没有回显。** 见 5.2 第 2 点：管道输入不回显，属正常现象。

---

## 八、提交信息

- GitHub 代码仓库：**https://github.com/nbnbclus/hjj666**
- 仓库内报告位置：`docs/实验报告-Terminal终端模式.md`、`docs/实验报告-飞书集成.md`
- 提交前检查：`git status --short` 中无 `.env`、无密钥、无 `__pycache__`