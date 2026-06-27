# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手，目标形态类似 Claude Code。启动后进入交互式终端界面，调用配置中的 LLM 后端，并流式打印回复。

当前阶段支持多轮对话、Agent Loop、工具调用、Plan Mode、结构化系统提示、五层权限系统、MCP 工具接入和 Skill 技能包。

## 安装

```powershell
python -m pip install -e ".[dev]"
```

## LLM 配置

复制 `configs/example.openai.yaml` 或 `configs/example.anthropic.yaml`，填入真实 `api_key`。

核心字段：
- `protocol`: `openai` 或 `anthropic`
- `model`: 模型名称
- `base_url`: API 地址
- `api_key`: 认证密钥

### SubAgent Worktree 隔离

需要独立工作目录的角色可在定义 frontmatter 中声明：

```yaml
---
name: Implementer
description: 在独立分支中实现任务
isolation: worktree
---
```

MonkeyCode 会从当前 `HEAD` 创建 `.monkeycode/worktrees/<任务名>` 和临时分支，把子 Agent 的文件、命令、hooks、MCP、项目指令、上下文与记忆绑定到该绝对目录。退出时，干净且无未推送提交的目录会自动清理；脏修改或未推送提交会保留并在结果中说明原因。

Worktree 环境初始化只执行配置中明确列出的规则，默认不会复制 `.env`：

```yaml
worktree:
  enabled: true
  root: ".monkeycode/worktrees"
  ttl_hours: 24
  copy_paths: [".env.local"]
  link_dirs: ["node_modules"]
  include_ignored: ["generated/runtime.json"]
  hooks_path: ".githooks"
```

## 启动

```powershell
python -m monkeycode --config path\to\config.yaml
```

或：

```powershell
monkeycode --config path\to\config.yaml
```

权限档位可通过启动参数切换：

```powershell
python -m monkeycode-permission-mode "Default permissions"
python -m monkeycode --permission-mode "Auto-review"
python -m monkeycode --permission-mode "Full access"
```

未传 `--permission-mode` 时默认使用 `Default permissions`。运行中也可以按 `Shift+Tab` 循环切换：
- `Default permissions`
- `Auto-review`
- `Full access`

退出命令：
- `/exit`
- `/quit`
- `exit`
- `quit`

## 模式命令

- `/plan`: 切换到计划模式，只允许读类工具。计划输出后会询问是否确认执行，输入 `y` 自动进入执行模式并继续，输入 `n` 保持计划模式。
- `/default`: 切换回默认执行模式，允许完整工具集参与实际修改。
- `/cancel`: 取消当前可取消的 Agent Loop 检查点。
- `/compact`: 手动触发上下文压缩，使用更窄的安全余量；如果当前历史仍在预算内，会提示无需压缩。

Plan Mode 允许：
- `read_file`
- `find_files`
- `search_code`
- `load_skill`

Plan Mode 拒绝：
- `write_file`
- `edit_file`
- `run_command`
- MCP 工具

## Agent Loop

MonkeyCode 会执行模型请求的工具调用，再把结构化结果回灌给模型。只要模型继续请求工具，Agent Loop 就会继续推进；当模型输出最终文本且不再请求工具时，本轮任务结束。

停止条件：
- 模型输出最终回复
- 达到 `max_iterations` 迭代上限
- 用户取消
- 连续请求未知工具达到上限
- Provider 或流式解析出错

终端只展示关键进度，例如工具开始、完成、失败和最终回复，不打印完整内部 JSON、认证头或 API key。

## 内置工具

内置六个核心工具：
- `read_file`: 读取工作区内文本文件。
- `write_file`: 创建或覆盖工作区内文本文件。
- `edit_file`: 按原文唯一匹配替换文件内容。
- `run_command`: 在工作区内执行命令并返回 `stdout`、`stderr`、`exit_code` 和超时状态。
- `find_files`: 按 glob 模式查找工作区内文件。
- `search_code`: 搜索工作区内文本文件内容，返回文件、行号和匹配行。

所有文件和搜索工具都限制在当前工作区内。命令工具的 `cwd` 也固定为当前工作区，并带有超时控制。

## Skill 技能包

MonkeyCode 支持把可复用的 AI 工作流封装成 Skill。每个 Skill 是一个目录，目录内必须包含 `SKILL.md`，可选包含 `tool.json` 和 `references/`。启动时会加载三层 Skill：

- 内置 Skill：随包分发。
- 用户级：`~/.monkeycode/skills/<name>/`
- 项目级：`<workspace>/.monkeycode/skills/<name>/`

同名覆盖优先级为：项目级 > 用户级 > 内置。

当前内置 Skill：

- `/commit`: 分析 git diff 并生成规范的 commit。
- `/review`: 客观审查代码变更与潜在问题。
- `/test`: 运行项目测试并分析失败原因。

命令：

- `/skill`: 列出当前已加载的 Skill。
- `/<skill-name>`: 显式调用某个 Skill。
- `load_skill`: 内置工具，按名称激活某个 Skill，把完整 SOP 注入后续上下文；该工具允许在 Plan Mode 下使用。
- `install_skill`: 内置工具，把第三方 Skill 安装到 `~/.monkeycode/skills/`。

`install_skill` 的 `source` 支持四种输入：

- HTTP(S) zip URL，例如 `https://example.com/frontend-design.zip`
- `file://` URL
- 本地 `.zip` 路径，例如 `C:\Users\ROG\.monkeycode\tmp\frontend-design.zip`
- 本地 Skill 目录，例如 `C:\Users\ROG\.monkeycode\tmp\frontend-design`

本地路径支持 `~`、`%USERPROFILE%` 等展开。这个兼容是为了避免 Agent 已经把 Skill 下载或生成到本地后，继续调用 `install_skill` 时因为缺少 `http://` / `https://` 协议而失败。

本轮已验证安装 `frontend-design`：

```text
C:\Users\ROG\.monkeycode\tmp\frontend-design
-> C:\Users\ROG\.monkeycode\skills\frontend-design
```

安装后重新启动 MonkeyCode，或让当前进程触发 Catalog reload 后，`/skill` 应能看到 `frontend-design`。

## Hook 自动化规则

MonkeyCode 支持用 YAML 声明 Hook 规则，在 Agent 生命周期事件发生时自动执行固定动作。规则由三部分组成：

- `event`: 触发事件，必填。
- `if`: 条件，可省略；省略时事件触发即执行。
- `action`: 动作，必填。

配置路径按顺序加载：

- 用户级：`~/.monkeycode/hooks.yaml`
- 项目级：`<workspace>/monkeycode.hooks.yaml`
- 本地级：`<workspace>/.monkeycode/hooks.local.yaml`

单条规则校验失败时会被跳过并输出 warning，其它合法规则继续生效。没有 Hook 配置时，现有对话、工具、Plan Mode 和权限行为保持不变。

支持事件：

- 会话级：`session.started`、`session.ended`、`session.resumed`、`session.cleared`
- 轮次级：`turn.started`、`turn.completed`、`turn.error`
- 消息级：`message.user_received`、`message.assistant_completed`、`message.prompt_before_build`、`message.prompt_after_build`
- 工具级：`tool.before`、`tool.after`、`tool.error`
- 系统级：`system.config_loaded`、`system.hooks_loaded`、`system.context_before_compact`、`system.context_after_compact`

条件匹配支持：

- `match: exact`
- `match: glob`
- `match: regex`
- `negate: true`
- `all` 或 `any` 二选一，不能混用

动作类型：

- `command`: 执行 shell 命令，复用现有 `run_command` 工具和权限系统。
- `prompt`: 注入提示词。`target: tool_result` 只允许在 `tool.before` 上使用，用于拦截工具并把拒绝原因作为工具结果回灌给模型。
- `http`: 发送 HTTP 请求并记录响应状态。
- `subagent`: 当前阶段只返回“尚未接入真实运行”的占位结果。

拦截危险命令示例：

```yaml
hooks:
  - id: block-dangerous-command
    event: tool.before
    if:
      all:
        - field: tool.name
          match: exact
          value: run_command
        - field: tool.arguments.command
          match: regex
          value: "(?i)remove-item|rm\\s+-rf"
    action:
      type: prompt
      target: tool_result
      content: "Hook 拦截：该命令命中项目安全策略，请改用更安全的读取或列出操作。"
```

Prompt 注入示例：

```yaml
hooks:
  - id: inject-project-reminder
    event: message.user_received
    action:
      type: prompt
      target: next_prompt
      content: "本项目回答默认使用中文，修改文件前先读取相关上下文。"
```

HTTP 通知、只跑一次、后台执行和超时示例：

```yaml
hooks:
  - id: notify-turn-completed
    event: turn.completed
    action:
      type: http
      method: POST
      url: "http://127.0.0.1:9000/hooks"
      body:
        source: monkeycode
    control:
      background: true
      timeout_seconds: 2

  - id: announce-session-once
    event: session.started
    action:
      type: command
      command: "python -c \"print('session started')\""
    control:
      once: true
      timeout_seconds: 3
```

当前边界：

- SubAgent 动作不启动真实子 Agent。
- `once` 只在当前进程生命周期内生效，不做持久化。
- 多条规则按配置层级和文件顺序执行，不支持显式优先级。

## MCP 工具

MonkeyCode 启动时会自动读取 MCP 配置，把外部 MCP Server 暴露的 tools 注册到现有工具中心。配置文件不存在时会安静跳过，只使用内置工具。

配置路径：
- 用户级：`~/.monkeycode/mcp.yaml`
- 项目级：`<workspace>/monkeycode.mcp.yaml`

合并规则：先读取用户级，再读取项目级；同名 server 由项目级覆盖用户级。

示例：

```yaml
mcp_servers:
  filesystem:
    transport: stdio
    command: npx
    args: ["-y", "@modelcontextprotocol/server-filesystem", "${PWD}"]
    env:
      TOKEN: "${TOKEN}"

  docs:
    transport: http
    url: "https://example.com/mcp"
    headers:
      Authorization: "Bearer ${MCP_TOKEN}"
```

规则：
- `transport: stdio` 需要 `command`，可选 `args` 和 `env`。
- `transport: http` 需要 `url`，可选 `headers`。
- `args`、`env`、`url`、`headers` 支持 `${VAR}` 环境变量展开。
- 缺失环境变量会返回 `ConfigError`，不会静默替换为空。
- MCP 工具注册名使用 `server__tool`，例如 `docs__search`。
- MCP 工具在 v1 默认视为可能有副作用：不进入 Plan Mode、不并发执行，并受 `Default permissions`、`Auto-review`、`Full access` 权限档位约束。

## 权限系统

MonkeyCode 在真实工具执行前经过五层权限判断：

1. 危险命令黑名单：硬拦截高危命令，例如 `rm -rf /`、`rm -rf C:\`、`Remove-Item -Recurse -Force C:\Windows`、`format C:`、磁盘分区清空等。
2. 路径沙箱：文件读写、编辑和可识别路径参数必须解析真实路径后仍位于当前 workspace 内，防止 `..` 和 symlink 逃逸。
3. 规则引擎：按工具名和目标模式匹配 `allow` 或 `deny`。
4. 权限模式：决定没有规则命中时如何处理。
5. 人在回路：需要确认时由 TUI 询问用户。

黑名单和路径沙箱是硬边界，不能被配置规则、`Full access` 权限档位或人工确认绕过。

### 权限档位

- `Default permissions`: 默认档位；读类工具默认允许，写文件和命令在无明确规则时需要人工确认。
- `Auto-review`: 审核档位；读类工具默认允许，写文件和命令在无明确规则时需要人工确认。
- `Full access`: 放行档位；没有规则命中时直接允许普通工具调用，但仍遵守黑名单、路径沙箱和显式 `deny` 规则。

非交互输入或 EOF 场景下，所有需要人工确认的操作默认拒绝。

### 权限配置路径

规则按优先级从高到低加载：
- 会话级临时规则：只存在内存中。
- 本地级：`<workspace>/.monkeycode/permissions.local.yaml`
- 项目级：`<workspace>/monkeycode.permissions.yaml`
- 用户级：`~/.monkeycode/permissions.yaml`

### 规则格式

最小 YAML 示例：

```yaml
rules:
  run_command(git *): allow
  run_command(rm *): deny
  write_file(*.env): deny
```

规则键格式为 `工具名(模式)`，结果只能是 `allow` 或 `deny`。模式支持精确匹配和 glob 匹配，例如 `run_command(git *)` 可以匹配 `git status`。

### 人工确认选项

当规则没有明确命中且权限模式要求确认时，TUI 会展示工具名、目标、当前权限模式和风险说明，然后等待输入：

- `y`: 本次允许，只影响当前工具调用。
- `s`: 本会话允许，会写入内存规则，后续同目标调用不再询问。
- `n`: 拒绝，返回结构化工具失败结果，Agent Loop 可继续调整策略。

## 上下文管理

MonkeyCode 会在每次 API 请求前管理上下文大小。第一层会优先处理工具结果：单个工具结果或同一轮工具结果合计过大时，完整结果会归档到 `<workspace>/.monkeycode/context/archives/`，对话历史里只保留预览、`archive_path` 和重新读取提示。

当整体历史接近窗口上限时，MonkeyCode 会调用当前 provider 生成结构化摘要，替换较早历史并保留近期原文。摘要请求不会携带工具能力，并会要求模型只输出正式摘要。压缩后的边界消息会提醒模型：摘要和预览不是完整事实来源，需要代码、文件或归档细节时必须重新调用 `read_file`，不要凭摘要脑补。

默认配置可以在 YAML 中覆盖：

```yaml
context:
  enabled: true
  context_window_tokens: 32000
  auto_safety_margin_tokens: 13000
  manual_safety_margin_tokens: 3000
  recent_tail_tokens: 10000
  recent_tail_min_messages: 5
  single_tool_result_tokens: 6000
  turn_tool_results_tokens: 12000
  archive_dir: ".monkeycode/context"
```

## 项目知识、会话和记忆

MonkeyCode 启动时会自动加载项目指令、会话存档和长期记忆索引，让新会话能继承项目约定，恢复会话时能接上历史上下文。

项目指令文件按优先级拼接，项目级内容排在用户级内容前面：
- `<workspace>/MONKEYCODE.md`
- `<workspace>/.monkeycode/instructions.md`
- `~/.monkeycode/instructions.md`

指令文件支持 `@include path/to/file.md` 引用其他 Markdown 文件。include 会限制嵌套深度、跳过循环引用，并阻止引用跳出当前项目或用户目录。

会话存档使用 JSONL 追加写入，默认保存在 `<workspace>/.monkeycode/sessions/`。启动时可以用会话 ID 恢复：

```powershell
python -m monkeycode --resume-session 20260626-120000-abcd
```

恢复时会跳过坏 JSONL 行；如果历史末尾存在没有配套工具结果的工具调用，会截断到最后一个完整边界；隔太久的恢复会插入时间跨度提醒。超过 30 天的会话会在启动时定期清理。

自动记忆分为 `preference`、`correction`、`project_knowledge`、`reference` 四类。项目级记忆保存在 `<workspace>/.monkeycode/memory/`，用户级记忆保存在 `~/.monkeycode/memory/`。每条记忆是带 frontmatter 的 Markdown，索引文件会在请求前注入上下文；当前用户消息优先于长期记忆。

## 当前边界

当前不支持：
- 网络请求限制
- 资源配额
- 审计日志
- Git 专用工具、浏览器工具、网络搜索工具或外部服务工具
- 向量索引、RAG 或代码语义索引
- MCP Resources、Prompts、Sampling、健康检查和自动重连
