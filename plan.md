# MonkeyCode MCP 客户端技术设计

## 架构概览

MCP Client v1 作为工具注册前置扩展接入 MonkeyCode。启动时先创建内置工具注册表，再读取 MCP 配置，逐个 server 建立 session，发现远端工具，并把远端工具包装为 MonkeyCode `Tool` 后注册进同一个 `ToolRegistry`。

整体流程：

1. CLI 加载 LLM 配置。
2. CLI 创建默认工具注册表。
3. CLI 读取用户级和项目级 MCP 配置。
4. MCP manager 尽力连接每个 server，执行 initialize 和 tools/list。
5. 每个远端工具被包装为 `server__tool`。
6. Agent Loop 使用现有工具定义列表和执行器。
7. MCP 工具执行时通过 cached session 调用 `tools/call`。
8. 退出时关闭所有 MCP session。

## 模块划分

### MCP 配置模块

职责：
- 读取 `~/.monkeycode/mcp.yaml` 和 `<workspace>/monkeycode.mcp.yaml`。
- 合并两层配置，项目级覆盖用户级。
- 校验 server 名称、transport 类型和必填字段。
- 展开 `${VAR}` 环境变量。
- 统一抛出 `ConfigError`。

核心数据：
- `McpConfig`
- `McpServerConfig`
- `StdioServerConfig`
- `HttpServerConfig`

### JSON-RPC 模块

职责：
- 生成递增 request id。
- 构造 JSON-RPC 2.0 request。
- 解析 response、error、notification。
- 按 request id 匹配响应。
- 把 JSON-RPC error 转为内部异常。

核心接口：
- `JsonRpcEndpoint.request(method, params)`
- `JsonRpcError`

### Transport 模块

职责：
- 提供统一的 send/request 能力。
- stdio transport 管理子进程 stdin/stdout/stderr。
- HTTP transport 发送 Streamable HTTP request。
- 支持关闭连接和清理资源。

stdio 决策：
- 使用子进程 stdin/stdout 的换行分隔 JSON。
- 每次写入后 flush。
- stdout 逐行读取并解析。
- stderr 作为诊断信息缓存。

HTTP 决策：
- 每个 request 用 POST。
- 请求头包含 `Accept: application/json, text/event-stream`。
- 请求头包含 `MCP-Protocol-Version: 2025-06-18`。
- JSON 响应直接解析。
- SSE 响应读取 `data:` 行并解析 JSON-RPC response。

### Session 模块

职责：
- 管理单个 MCP Server 的生命周期。
- 执行 `initialize`。
- 执行 `tools/list`。
- 执行 `tools/call`。
- 记录 server 名称和诊断错误。
- 关闭 transport。

### Tool 适配模块

职责：
- 把远端 MCP tool 包装为 MonkeyCode `Tool`。
- `name` 使用 `server__tool`。
- `description` 包含远端描述和来源 server。
- `parameters_schema` 使用 `inputSchema`，缺失时使用空 object schema。
- `policy` 使用 side-effect 策略：不进 Plan Mode、不并发、可能有副作用。
- `execute()` 调用 `tools/call` 并转换 `ToolResult`。

### Manager/Registry 集成

职责：
- 持有多个 session。
- 启动时尽力注册 MCP tools。
- 单 server 失败时记录失败并继续。
- 提供关闭方法，供 TUI 结束时清理。

## 核心接口

### MCP 配置路径

```text
~/.monkeycode/mcp.yaml
<workspace>/monkeycode.mcp.yaml
```

### MCP 配置格式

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

### Tool 命名

```text
<server_name>__<remote_tool_name>
```

### MCP ToolPolicy

```text
category="side_effect"
allowed_in_plan_mode=False
can_run_parallel=False
has_side_effects=True
```

## 数据流

### 启动注册

1. `main()` 解析 CLI 参数。
2. `create_default_registry()` 注册内置工具。
3. `load_mcp_config(workspace)` 读取两层 MCP YAML。
4. `McpToolManager.connect_and_register(registry)` 遍历 server。
5. 每个 server 成功后注册远端工具；失败则记录诊断。
6. `ToolExecutor` 使用已经包含内置工具和 MCP 工具的 registry。

### 工具调用

1. 模型请求 `server__tool`。
2. `ToolScheduler` 检查 Plan Mode 策略。
3. `ToolExecutor` 做参数 schema 校验和权限判断。
4. `McpTool.execute()` 调用 session 的 `tools/call`。
5. session 通过 transport 发送 JSON-RPC request。
6. response 转换为 `ToolResult` 回灌给 Agent Loop。

### 关闭清理

1. TUI 退出时调用 executor 或 manager 的 close hook。
2. manager 关闭所有 session。
3. stdio transport 关闭 stdin 并终止残留子进程。
4. HTTP transport 关闭连接资源。

## 关键技术决策及理由

### MCP 配置独立于 LLM 配置

理由：
- 避免扩大现有 `config.yaml` 的职责。
- MCP server 数量和凭证可能随项目变化，更适合独立文件。
- 用户级和项目级合并规则更清晰。

### MCP 工具统一视为可能有副作用

理由：
- v1 无法可靠判断远端工具是否只读。
- 默认不进 Plan Mode 可以避免计划阶段误执行外部副作用。
- 先保证安全边界，后续可增加只读标注白名单。

### 单 server 失败不阻塞启动

理由：
- MCP server 是增强能力，不应该破坏内置工具和基础聊天。
- 多 server 场景下失败隔离能提升可用性。
- 诊断信息保留给用户排查即可。

### stdio 和 HTTP 共用 JSON-RPC 层

理由：
- 两种传输只负责收发字节或 HTTP payload。
- request id、error 解析和响应匹配逻辑应只实现一次。
- 后续增加 transport 时可以复用 session 和 tool adapter。

## 风险和回退方案

### HTTP SSE 响应格式差异

风险：不同 server SSE 事件字段可能略有差异。

回退：v1 只解析标准 `data:` JSON 行；解析不到时返回结构化 MCP 连接错误。

### stdio server 卡死

风险：子进程不返回响应会阻塞工具调用。

回退：复用现有工具超时；transport request 支持超时，超时后返回结构化失败。

### 远端 schema 不标准

风险：`inputSchema` 缺失或不是 object。

回退：缺失时降级为空 object schema；非 object 时包装为 object，避免注册阶段崩溃。

### 工具名称包含非法字符

风险：远端 MCP tool 名称可能不符合当前模型工具名限制。

回退：对 server 和 tool 名做保守规范化，只保留字母、数字、下划线和短横线，并在冲突时跳过并记录诊断。
