# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手。它拥有自己的 Agent Runtime，
可以在工作区中读取和修改代码、执行命令、调用工具，并通过权限系统控制有副作用的
操作。

MonkeyCode 面向类似 Claude Code 的交互场景：用户描述目标，Agent 检查项目、调用
工具并持续推进，直到完成任务或遇到需要用户决定的问题。

## 主要能力

- 持久全屏 TUI：顶部状态、中间对话、底部输入与权限栏。
- Agent Loop：模型可以连续调用工具，并根据工具结果继续推理。
- 内置文件、搜索和命令工具。
- `Plan`、`Execute` 和普通对话模式。
- `Default permissions`、`Auto-review`、`Full access` 三种权限档位。
- 子 Agent、后台任务和 Git worktree 隔离。
- OpenAI 与 Anthropic 协议兼容 Provider。
- MCP 工具接入、Skill 技能包和 Hook 自动化。
- 项目指令、会话恢复、长期记忆与上下文自动压缩。

## 环境要求

- Python 3.10 或更高版本
- Windows、Linux 或 macOS 终端
- 一个 OpenAI 或 Anthropic 兼容 API
- 使用 worktree 隔离时，当前目录必须是 Git 仓库

## 安装

克隆项目后，在仓库根目录执行：

```powershell
python -m pip install -e ".[dev]"
```

只安装运行依赖：

```powershell
python -m pip install -e .
```

## 快速开始

在准备使用 MonkeyCode 的项目目录中创建 `monkeycode.yaml`：

```yaml
protocol: openai
model: gpt-4o-mini
base_url: https://api.openai.com/v1
api_key: ${MONKEYCODE_API_KEY}

options:
  temperature: 0.7

context:
  enabled: true
  context_window_tokens: 32000
  auto_safety_margin_tokens: 13000
  manual_safety_margin_tokens: 3000
```

启动 MonkeyCode：

```powershell
monkeycode
```

也可以显式指定配置：

```powershell
monkeycode --config path\to\config.yaml
```

未传入 `--config` 时，MonkeyCode 会依次寻找当前目录中的 `monkeycode.yaml` 和
`config.yaml`。

Anthropic 配置示例：

```yaml
protocol: anthropic
model: claude-sonnet-4-5
base_url: https://api.anthropic.com
api_key: ${MONKEYCODE_API_KEY}

options:
  max_tokens: 2048
```

在 `config.yaml` 同目录创建不会提交到 Git 的 `.env`：

```dotenv
MONKEYCODE_API_KEY=your-real-api-key
```

MonkeyCode 启动时会读取该文件，并解析配置中的 `${MONKEYCODE_API_KEY}`。如果系统
环境变量中已经存在同名变量，系统环境变量优先，`.env` 不会覆盖它。

## 基本使用

启动后直接输入任务，例如：

```text
检查登录接口为什么返回 500，修复后运行相关测试
```

MonkeyCode 会读取代码、定位调用链、执行必要修改，并在结束时汇报结果和实际验证。

常用命令：

| 命令 | 用途 |
| --- | --- |
| `/help` | 显示当前可用命令 |
| `/plan` | 进入只读计划模式 |
| `/do` | 按已确认计划执行 |
| `/compact` | 手动压缩上下文 |
| `/clear` | 清空当前会话并创建新 session |
| `/resume` | 从历史会话恢复 |
| `/status` | 显示运行状态 |
| `/session` | 显示当前会话信息 |
| `/memory` | 显示已加载的记忆 |
| `/permission` | 显示当前权限档位 |
| `/skill` | 列出已加载的 Skill |
| `/exit`、`/quit` | 退出 MonkeyCode |

在 TUI 中按 `Shift+Tab` 可以循环切换权限档位。

## Agent 模式

### 普通对话

用于问答和轻量检查。只有确实需要时才调用工具。

### Plan

使用 `/plan` 进入。该模式只允许读取和搜索，不修改文件或执行有副作用的命令。计划
完成后可以使用 `/do` 继续执行。

### Execute

允许 Agent 使用当前权限范围内的工具完成任务，包括修改文件和运行命令。

## 内置工具

| 工具 | 用途 |
| --- | --- |
| `read_file` | 读取工作区内的文本文件 |
| `write_file` | 创建或覆盖文本文件 |
| `edit_file` | 按唯一原文匹配修改文件 |
| `find_files` | 使用 glob 查找路径 |
| `search_code` | 搜索文本、符号和匹配行 |
| `run_command` | 在工作区内执行带超时控制的命令 |
| `Agent` | 启动同步或后台子 Agent |
| `TaskList`、`TaskGet`、`TaskStop` | 管理后台任务 |
| `SendMessage` | 向后台任务发送消息 |
| `load_skill`、`install_skill` | 加载或安装 Skill |

文件工具和命令执行受工作区沙箱及权限系统约束。外部 MCP Server 暴露的工具也会注册
到同一工具中心。

## 权限系统

启动时可以选择权限档位：

```powershell
monkeycode --permission-mode "Default permissions"
monkeycode --permission-mode "Auto-review"
monkeycode --permission-mode "Full access"
```

- `Default permissions`：读取默认放行，写入和命令通常需要确认。
- `Auto-review`：对潜在副作用保持人工审核。
- `Full access`：普通工具默认放行，但不会绕过危险命令黑名单、路径沙箱和显式
  `deny` 规则。

权限规则从以下位置加载：

```text
~/.monkeycode/permissions.yaml
<workspace>/monkeycode.permissions.yaml
<workspace>/.monkeycode/permissions.local.yaml
```

示例：

```yaml
rules:
  run_command(git status): allow
  run_command(rm *): deny
  write_file(*.env): deny
```

需要人工确认时：

- `y`：仅本次允许。
- `s`：本会话允许相同目标。
- `n`：拒绝并把结构化失败结果返回给 Agent。

## 子 Agent 与 worktree

MonkeyCode 内置 `general-purpose`、`explore`、`plan` 和 `security-reviewer` 子 Agent。
模型可以通过 `Agent` 工具为独立任务选择角色、前台或后台运行方式以及隔离方式。

使用 `isolation: "worktree"` 时，MonkeyCode 会从当前 `HEAD` 创建独立分支和目录：

```text
<workspace>/.monkeycode/worktrees/<task-name>
```

子 Agent 的文件和命令工具会绑定到该目录，不会直接修改主工作区。脏修改或包含未合并
提交的 worktree 会被保留，避免结果丢失。

配置示例：

```yaml
enableSubAgentBackground: true

worktree:
  enabled: true
  root: ".monkeycode/worktrees"
  ttl_hours: 24
  copy_paths: [".env.local"]
  link_dirs: ["node_modules"]
  include_ignored: []
  hooks_path: ".githooks"
```

项目也可以在 `.monkeycode/agents/` 中添加自定义子 Agent 定义。

## 扩展能力

### Skill

Skill 是包含 `SKILL.md` 的可复用工作流，可选附带专用工具和参考资料。加载优先级为：

```text
<workspace>/.monkeycode/skills/
~/.monkeycode/skills/
MonkeyCode 内置 Skills
```

项目级同名 Skill 会覆盖用户级和内置版本。使用 `/skill` 查看目录，或使用
`/<skill-name>` 调用。

### MCP

MCP 配置从以下位置加载：

```text
~/.monkeycode/mcp.yaml
<workspace>/monkeycode.mcp.yaml
```

示例：

```yaml
mcp_servers:
  filesystem:
    transport: stdio
    command: npx
    args: ["-y", "@modelcontextprotocol/server-filesystem", "${PWD}"]

  docs:
    transport: http
    url: "https://example.com/mcp"
    headers:
      Authorization: "Bearer ${MCP_TOKEN}"
```

当前支持 `stdio` 和 HTTP transport。MCP 工具使用 `server__tool` 作为注册名，并经过
MonkeyCode 的权限系统。

### Hook

Hook 可以在会话、轮次、消息和工具事件发生时执行 `command`、`prompt` 或 `http`
动作。`subagent` 动作类型目前可以配置和记录，但尚未连接到真实子 Agent 执行。

配置位置：

```text
~/.monkeycode/hooks.yaml
<workspace>/monkeycode.hooks.yaml
<workspace>/.monkeycode/hooks.local.yaml
```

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
      content: "该命令命中项目安全策略，请改用更安全的操作。"
```

## 项目指令、会话与记忆

MonkeyCode 会把以下指令文件注入 system prompt：

```text
<workspace>/MONKEYCODE.md
<workspace>/.monkeycode/instructions.md
~/.monkeycode/instructions.md
```

指令文件支持 `@include path/to/file.md`。include 会限制深度、防止循环，并禁止越过
对应的项目或用户目录。

会话默认保存在 `<workspace>/.monkeycode/sessions/`。可以通过命令行恢复：

```powershell
monkeycode --resume-session <session-id>
```

长期记忆保存在：

```text
<workspace>/.monkeycode/memory/
~/.monkeycode/memory/
```

当工具结果或对话历史接近上下文预算时，MonkeyCode 会归档大型结果并自动压缩较早
历史，同时保留近期消息。

## 开发与测试

运行完整测试：

```powershell
python -m pytest -q
```

检查命令行入口：

```powershell
python -m monkeycode --help
```

项目结构：

```text
monkeycode/
├── agent.py          # Agent Loop
├── tui.py            # 终端交互
├── permissions.py    # 权限判断
├── tools/            # 内置工具
├── subagent/         # 子 Agent 定义
├── worktree/         # Git worktree 隔离
├── skills/           # Skill 系统
├── mcp/              # MCP 客户端
└── hooks/            # Hook 系统
```

## 当前边界

- Provider 协议目前支持 `openai` 和 `anthropic`。
- MCP 当前以工具接入为主，不支持 Resources、Prompts 和 Sampling。
- 没有内置浏览器、网络搜索、向量索引或代码语义索引。
- worktree 隔离依赖 Git，非 Git 项目无法使用。

## License

当前仓库尚未提供 License 文件。公开发布或接受外部贡献前，应先确定许可证。
