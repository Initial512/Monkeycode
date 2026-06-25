# MonkeyCode MCP 客户端需求说明

## 背景

MonkeyCode 已经具备 Provider、工具系统、Agent Loop、Plan Mode 和权限模式。当前工具只能来自内置实现，无法在启动时接入外部 MCP Server 提供的能力。为了让 MonkeyCode 能复用标准 MCP 生态中的工具，需要实现一个 MCP Client v1，在不改变模型使用体验的前提下，把远端工具发现、注册和调用纳入现有工具中心。

## 目标

1. MonkeyCode 启动时能够读取用户级和项目级 MCP 配置。
2. MonkeyCode 能够连接多个 MCP Server，并完成初始化、工具发现和工具调用。
3. MCP 工具能够被包装为现有统一 Tool 接口，Agent 使用时不需要知道工具来自 MCP。
4. 单个 MCP Server 失败时，不影响内置工具和其他 MCP Server。
5. MCP 工具默认被视为可能有副作用，遵守现有执行模式、Plan Mode 边界和权限系统。

## 功能需求

1. 系统必须支持用户级 MCP 配置和项目级 MCP 配置，项目级同名 server 覆盖用户级 server。
2. MCP 配置必须使用 `mcp_servers` map 表示 server 列表，每个 key 是 server 名称。
3. stdio server 必须支持 `transport`、`command`、`args`、`env` 字段。
4. HTTP server 必须支持 `transport`、`url`、`headers` 字段。
5. 配置中的 `args`、`env`、`url` 和 `headers` 必须支持 `${VAR}` 环境变量展开。
6. 缺失环境变量时必须抛出清晰的 `ConfigError`，不能静默替换为空字符串。
7. MCP Client 必须按 JSON-RPC 2.0 发送请求并按 request id 匹配响应。
8. stdio 传输必须启动子进程，通过 stdin 写入换行分隔 JSON-RPC，通过 stdout 逐行读取 JSON-RPC。
9. Streamable HTTP 传输必须通过 POST 发送 JSON-RPC request，并支持 `application/json` 与 `text/event-stream` 响应。
10. HTTP 请求必须携带 MCP 协议版本信息。
11. 每个 MCP Server 必须执行 `initialize -> tools/list -> tools/call` 流程。
12. `tools/list` 返回的工具必须注册为 `server__tool` 格式，避免远端工具重名冲突。
13. MCP 工具描述必须保留远端描述，并标注来源 server。
14. MCP 工具参数 schema 必须使用远端 `inputSchema`，缺失时降级为空 object schema。
15. MCP 工具执行时必须调用远端 `tools/call`，并把远端内容转换为 MonkeyCode `ToolResult`。
16. 远端工具错误或连接异常必须转换为结构化失败结果，不得导致 Agent Loop 崩溃。
17. 启动阶段单个 server 初始化或列工具失败时，必须跳过该 server 并记录诊断信息。
18. 程序退出或执行器关闭时，必须清理 stdio 子进程和 HTTP 连接。
19. MCP 工具默认不得进入 Plan Mode。
20. MCP 工具默认不得并发执行，并且必须走现有权限模式。

## 非功能需求

1. MCP 接入不能破坏内置工具的注册、执行、权限和测试。
2. MCP 配置错误必须和现有配置错误一样使用 `ConfigError` 表达。
3. MCP 连接失败必须可诊断，但不能让 MonkeyCode 无法启动基本聊天和内置工具。
4. JSON-RPC、transport、session 和工具适配层应保持模块边界清晰，方便后续支持资源、提示词或重连。
5. 自动化测试必须覆盖配置合并、环境变量展开、JSON-RPC 响应匹配、stdio、HTTP JSON、HTTP SSE、工具适配和失败隔离。

## 边界和不做的事情

1. 本阶段不实现 MCP Resources、Prompts、Sampling。
2. 本阶段不实现 OAuth 或 Authorization 流程，只透传配置中的 headers。
3. 本阶段不实现 server 健康检查和自动重连。
4. 本阶段不实现网络请求权限系统或资源配额。
5. 本阶段不实现 MCP server 发起的 sampling、roots、elicitation 请求。
6. 本阶段不改变内置工具名称和现有 Provider 协议。
7. 本阶段不改变项目名称，继续使用 MonkeyCode。

## 验收标准

1. 用户级和项目级 MCP YAML 可以正确合并，同名 server 由项目级覆盖。
2. stdio 和 HTTP 配置字段缺失时返回清晰 `ConfigError`。
3. `${VAR}` 可以正确展开，缺失变量返回 `ConfigError`。
4. JSON-RPC request id 递增，响应按 id 匹配，错误响应被解析为结构化错误。
5. fake stdio MCP Server 可以完成 initialize、tools/list、tools/call。
6. fake HTTP MCP Server 可以通过 JSON 响应和 SSE 响应完成工具调用。
7. MCP 工具按 `server__tool` 注册，参数 schema 和描述映射正确。
8. MCP 工具调用成功时返回 `ToolResult(success=True)`，失败时返回 `error_type="mcp_tool_error"` 或明确连接错误。
9. 一个 MCP Server 挂掉时，另一个 MCP Server 的工具仍可注册和执行。
10. MCP 工具在执行模式可调用，在 Plan Mode 默认被拒绝。
11. MCP 工具受现有权限模式约束，默认视为可能有副作用。
12. `python -m pytest` 通过。
13. 端到端验收能证明本地 fake stdio server 被加载、工具被发现、工具被调用，且失败 server 不影响内置工具。
14. 若当前 Windows 环境没有 `tmux`，验收报告必须记录 `tmux -V` 原始错误，并给出 PowerShell stdin/stdout 替代证据。
