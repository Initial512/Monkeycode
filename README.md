# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手，目标形态类似 Claude Code。启动后进入交互式终端界面，调用配置中的 LLM 后端，并流式打印回复。

当前阶段支持多轮对话、Agent Loop、工具调用、Plan Mode、结构化系统提示、五层权限系统和 MCP 工具接入。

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
python -m monkeycode --permission-mode "Default permissions"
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
