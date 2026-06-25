# MonkeyCode MCP 客户端任务拆解

## 文件范围

新增文件：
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

修改文件：
- `monkeycode/cli.py`
- `monkeycode/tools/__init__.py`
- `monkeycode/tools/executor.py`
- `README.md`
- `checklist.md`

## 任务列表

### 1. MCP 配置加载

步骤：
- 新增 MCP 配置数据结构。
- 实现用户级和项目级 YAML 读取。
- 实现项目级覆盖用户级。
- 实现 `${VAR}` 环境变量展开。
- 实现 stdio/http 必填字段校验。

验证：
- 新增单元测试覆盖合并、覆盖、缺失字段和缺失环境变量。

### 2. JSON-RPC 基础层

步骤：
- 实现 JSON-RPC request 构造。
- 实现递增 request id。
- 实现 response/error 解析。
- 实现 id 不匹配和错误响应处理。

验证：
- 新增单元测试覆盖 id 递增、id 匹配和 error 解析。

### 3. stdio transport

步骤：
- 实现 stdio 子进程启动。
- 实现 stdin 写入换行 JSON。
- 实现 stdout 逐行读取 JSON。
- 缓存 stderr 诊断信息。
- 实现关闭和进程清理。

验证：
- 使用 fake stdio MCP server 完成 initialize、tools/list、tools/call。

### 4. Streamable HTTP transport

步骤：
- 实现 HTTP POST JSON-RPC request。
- 添加 MCP 协议版本和 Accept headers。
- 支持 JSON 响应。
- 支持 SSE `data:` 响应。
- 实现关闭方法。

验证：
- 使用本地 fake HTTP server 测试 JSON 响应和 SSE 响应。

### 5. MCP session 和 manager

步骤：
- 实现单 server session。
- 实现 initialize、tools/list、tools/call。
- 实现 manager 连接多个 server。
- 单 server 失败时记录诊断并继续。
- 实现统一 close。

验证：
- 集成测试覆盖一个 server 失败另一个仍成功注册。

### 6. Tool 适配和工具注册

步骤：
- 实现 `McpTool`。
- 映射 `inputSchema`、description 和 `tools/call` 结果。
- 设置 MCP 工具策略为 side-effect。
- 接入默认 registry 创建流程。

验证：
- 单元测试覆盖 schema、description、成功结果和远端错误映射。
- 集成测试覆盖执行模式可调用、Plan Mode 默认拒绝。

### 7. CLI 和 TUI 生命周期接入

步骤：
- CLI 启动时加载 MCP 配置并注册工具。
- 保留 MCP 配置错误的清晰输出。
- TUI 退出时关闭 MCP manager。
- README 增加 MCP 配置说明和模式边界。

验证：
- CLI 测试覆盖 MCP loader 接入。
- 手动或脚本 E2E 覆盖 fake stdio server。

### 8. 全量验收

步骤：
- 运行 `python -m pytest`。
- 按 AGENTS.md 检查 `tmux -V`。
- 若无 tmux，使用 PowerShell stdin/stdout 替代 E2E。
- 对照 checklist.md 逐项记录证据。

验证：
- 测试全部通过。
- E2E 能证明 MCP 工具发现、调用和失败隔离。
