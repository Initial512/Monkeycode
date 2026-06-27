# MonkeyCode 当前项目进度

更新时间：2026-06-25

## 项目状态概览

MonkeyCode 当前是一个 Python 终端 AI 编程助手，已有能力包括：

- OpenAI / Anthropic Provider 抽象
- 流式对话和多轮记忆
- TUI 启动界面与小猴子像素图标
- 六个内置工具：`read_file`、`write_file`、`edit_file`、`run_command`、`find_files`、`search_code`
- Agent Loop：模型可连续请求工具直到完成任务
- Plan Mode：`/plan` 进入计划模式，计划结束后询问用户 `y/n` 是否执行；`/default` 切回执行模式
- 权限系统：`Default permissions`、`Auto-review`、`Full access`
- 系统提示词模块化
- MCP Client v1 初版

## 最近完成的章节：MCP Client v1

本轮已按 `mew-spec` 流程把 MCP 章节落到四份文档：

- `docs/features/subagent-worktree/spec.md`
- `docs/features/subagent-worktree/plan.md`
- `docs/features/subagent-worktree/task.md`
- `docs/features/subagent-worktree/checklist.md`

已实现 MCP Client v1：

- 启动时读取 MCP 配置：
  - 用户级：`~/.monkeycode/mcp.yaml`
  - 项目级：`<workspace>/monkeycode.mcp.yaml`
- 项目级同名 server 覆盖用户级同名 server。
- 支持 `${VAR}` 环境变量展开，缺失变量返回 `ConfigError`。
- 支持两种传输：
  - stdio：本地子进程，stdin/stdout 换行分隔 JSON-RPC。
  - Streamable HTTP：POST JSON-RPC，支持 `application/json` 和 `text/event-stream`。
- JSON-RPC 2.0 request id 递增并按 id 匹配响应。
- MCP session 执行：
  - `initialize`
  - `tools/list`
  - `tools/call`
- MCP tool 注册名格式为 `server__tool`，例如 `docs__search`。
- MCP tool 被包装成现有 `Tool` 接口。
- MCP tool 默认视为可能有副作用：
  - 不进入 Plan Mode
  - 不并发执行
  - 受现有权限系统约束
- 单个 MCP Server 初始化失败或列工具失败时，只跳过该 server，不影响内置工具和其他 MCP Server。
- 程序退出时通过 executor close callback 清理 MCP session。

## MCP 相关新增文件

- `monkeycode/mcp/__init__.py`
- `monkeycode/mcp/config.py`
- `monkeycode/mcp/jsonrpc.py`
- `monkeycode/mcp/transports.py`
- `monkeycode/mcp/client.py`
- `monkeycode/mcp/tools.py`
- `tests/test_mcp_config.py`
- `tests/test_mcp_jsonrpc.py`
- `tests/test_mcp_tools.py`
- `tests/test_mcp_integration.py`

## MCP 相关修改文件

- `monkeycode/cli.py`
  - 启动时创建默认 registry 后加载 MCP tools。
  - 注册 MCP manager 的关闭回调。
- `monkeycode/tools/__init__.py`
  - `create_default_executor()` 支持传入已有 registry。
- `monkeycode/tools/executor.py`
  - 增加 `add_close_callback()` 和 `close()`，用于清理 MCP session。
- `README.md`
  - 重写为干净 UTF-8 中文文档。
  - 新增 MCP 配置、工具命名和 Plan Mode 边界说明。
- `docs/features/subagent-worktree/` 中的 `spec.md`、`plan.md`、`task.md`、`checklist.md`
  - 已覆盖为 MCP 章节内容。

## 已验证结果

新增 MCP 测试：

```powershell
python -m pytest tests/test_mcp_config.py tests/test_mcp_jsonrpc.py tests/test_mcp_tools.py tests/test_mcp_integration.py
```

结果：

```text
17 passed
```

全量测试：

```powershell
python -m pytest
```

结果：

```text
144 passed, 1 skipped
```

格式检查：

```powershell
git diff --check
```

结果：

```text
无 whitespace 错误，只有 Windows LF/CRLF 提示。
```

端到端验收：

- 按 `AGENTS.md` 要求先执行了 `tmux -V`。
- 当前 Windows PowerShell 环境没有 tmux。
- 原始错误：

```text
tmux : 无法将“tmux”项识别为 cmdlet、函数、脚本文件或可运行程序的名称。
```

已用 PowerShell/Python 替代 E2E：

- 临时生成 fake stdio MCP server。
- 临时生成 `monkeycode.mcp.yaml`。
- 验证 `good__echo` MCP tool 注册成功。
- 验证内置 `read_file` 仍存在。
- 验证 `good__echo` 调用成功，输出 `echo: e2e`。
- 验证坏 server 失败不影响好 server 和内置工具。

替代 E2E 输出摘要：

```text
registered_good= True
builtin_read_file= True
tool_success= True
tool_output= echo: e2e
bad_server_failed= True
stage=done
```

## 当前工作区状态

最近一次 `git status --short`：

```text
 M AGENTS.md
 M README.md
 M checklist.md
 M monkeycode/cli.py
 M monkeycode/tools/__init__.py
 M monkeycode/tools/executor.py
 M monkeycode/tui.py
 M plan.md
 M spec.md
 M task.md
 M tests/test_cli.py
 M tests/test_permission_integration.py
 M tests/test_tui.py
?? hello.txt
?? monkeycode/mcp/
?? tests/test_mcp_config.py
?? tests/test_mcp_integration.py
?? tests/test_mcp_jsonrpc.py
?? tests/test_mcp_tools.py
```

注意：

- `AGENTS.md`、`monkeycode/tui.py`、`tests/test_cli.py`、`tests/test_permission_integration.py`、`tests/test_tui.py`、`hello.txt` 中有一部分是 MCP 之前章节遗留或用户侧已有改动。
- 本轮没有回滚这些已有改动。
- `hello.txt` 是未跟踪文件，当前看起来与 MCP 功能无关。

## 新对话建议接续事项

如果新对话继续开发，建议先做这几步：

1. 读取 `进度.md`。
2. 运行 `git status --short`，确认工作区和这里记录是否一致。
3. 如需提交，先决定是否把 MCP 之前遗留的 TUI/权限改动一起提交，还是只提交 MCP 相关文件。
4. 如继续下一章功能，继续使用 `mew-spec`，在对应的 `docs/features/<feature>/` 中先更新 `spec.md`、`plan.md`、`task.md`、`checklist.md`，再实现。

## 新对话第一句话建议

```text
请先阅读 C:\Users\ROG\Documents\code\进度.md 和当前 git status，接着继续维护 MonkeyCode；不要回滚已有改动，先告诉我当前工作区哪些改动属于 MCP，哪些是之前遗留的。
```
