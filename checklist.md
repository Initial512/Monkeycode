# MonkeyCode MCP 客户端验收清单

## 配置行为

- [ ] 用户级 `~/.monkeycode/mcp.yaml` 可以被读取。
- [ ] 项目级 `<workspace>/monkeycode.mcp.yaml` 可以被读取。
- [ ] 项目级同名 server 覆盖用户级同名 server。
- [ ] stdio server 缺少 `command` 时返回 `ConfigError`。
- [ ] HTTP server 缺少 `url` 时返回 `ConfigError`。
- [ ] 未知 `transport` 返回 `ConfigError`。
- [ ] `${VAR}` 可以在 `args`、`env`、`url`、`headers` 中展开。
- [ ] 缺失环境变量返回 `ConfigError`，错误信息包含变量名。

## JSON-RPC 和传输

- [ ] JSON-RPC request id 按调用递增。
- [ ] JSON-RPC response 能按 id 正确匹配。
- [ ] JSON-RPC error response 转为结构化异常。
- [ ] fake stdio server 可以完成 initialize。
- [ ] fake stdio server 可以完成 tools/list。
- [ ] fake stdio server 可以完成 tools/call。
- [ ] fake HTTP server 的 JSON 响应可以被解析。
- [ ] fake HTTP server 的 SSE `data:` 响应可以被解析。
- [ ] HTTP 请求包含 `MCP-Protocol-Version: 2025-06-18`。

## 工具适配

- [ ] MCP 工具注册名为 `server__tool`。
- [ ] MCP 工具描述包含远端描述和来源 server。
- [ ] MCP `inputSchema` 映射到 `parameters_schema`。
- [ ] 缺失 `inputSchema` 时使用空 object schema。
- [ ] 成功的 `tools/call` 返回 `ToolResult(success=True)`。
- [ ] 远端工具错误返回 `ToolResult(success=False, error_type="mcp_tool_error")`。
- [ ] 断开的 server 工具调用返回结构化失败，不抛崩 Agent Loop。

## 集成边界

- [ ] 内置工具仍然注册并可用。
- [ ] 单个 MCP Server 初始化失败时，其他 server 工具仍注册成功。
- [ ] MCP 工具在执行模式下可以调用。
- [ ] MCP 工具在 Plan Mode 默认返回 `tool_not_allowed_in_plan_mode`。
- [ ] MCP 工具策略为有副作用、不并发、受现有权限系统约束。
- [ ] MCP 配置不存在时 MonkeyCode 正常启动，只使用内置工具。

## 验证命令

- [ ] `python -m pytest` 通过。
- [ ] `tmux -V` 已执行并记录结果。
- [ ] 如果没有 tmux，PowerShell stdin/stdout E2E 已覆盖 fake stdio server 加载、工具发现、工具调用和失败 server 隔离。

## 通过标准

全部清单项有命令输出、测试结果或可复现步骤作为证据；失败项必须说明实际结果、影响范围和修复状态。
