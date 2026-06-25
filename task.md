# MonkeyCode 上下文管理任务拆解

## 文件范围

新增或重点修改：

- `monkeycode/config.py`
- `monkeycode/events.py`
- `monkeycode/session.py`
- `monkeycode/agent.py`
- `monkeycode/tui.py`
- `monkeycode/context.py` 或 `monkeycode/context/`
- `tests/test_context_*.py`
- `tests/test_agent_runner.py`
- `tests/test_tui.py`
- `configs/example.openai.yaml`
- `configs/example.anthropic.yaml`
- `README.md`

## 任务 1：配置与基础数据结构

步骤：

1. 增加上下文管理配置结构，支持顶层 `context` 配置段。
2. 设置默认值：启用、`32000` 窗口、自动余量 `13000`、手动余量 `3000`、近期保留 `10000` token、至少 `5` 条消息、单结果阈值 `6000`、批量工具结果阈值 `12000`、归档目录 `.monkeycode/context`。
3. 将配置传入 Agent/TUI 初始化路径。
4. 为压缩状态增加必要事件或 metadata，供终端输出简短状态。

验证：

- 新增配置单测：未配置时使用默认值；配置覆盖生效；非法数值返回明确配置错误。
- 运行：`python -m pytest tests/test_config.py tests/test_agent_events.py`

依赖：无。

## 任务 2：Token 近似估算

步骤：

1. 实现字符数到 token 的近似估算。
2. 支持记录最近一次 provider usage，并用 usage 作为估算锚点。
3. 估算范围覆盖系统提示、动态提示、工具定义和会话消息。
4. 暴露“是否超过目标预算”的判断结果，区分自动余量和手动余量。

验证：

- 单测覆盖：无 usage、存在 usage、新增消息估算、自动/手动余量判断。
- 运行：`python -m pytest tests/test_context_estimator.py`

依赖：任务 1。

## 任务 3：工具结果轻量归档

步骤：

1. 实现 workspace 内归档目录创建和归档文件写入。
2. 将完整 `ToolResult.to_dict()` 写为 UTF-8 JSON。
3. 对单个超阈值工具结果生成预览消息。
4. 对同一批工具结果按大小从大到小依次归档，直到合计低于阈值。
5. 保持 `role="tool"` 和 `tool_call_id` 不变，避免破坏 provider 工具结果关联。

验证：

- 单测覆盖：单结果归档、批量归档顺序、未超阈值不归档、归档文件内容可读、压缩消息包含 `archive_path` 和提示。
- 运行：`python -m pytest tests/test_context_archiver.py tests/test_session.py`

依赖：任务 1。

## 任务 4：重量兜底摘要

步骤：

1. 实现近期尾部保留算法：约 `10000` token 或至少 `5` 条消息。
2. 构造摘要请求消息，要求固定结构、禁止工具、先分析草稿但只返回正式摘要。
3. 使用当前 provider 发起摘要请求，不传 tools，并设置 `allow_tool_calls=False`。
4. 摘要成功后替换较早历史，追加边界消息。
5. 摘要失败时不修改原历史；连续失败 3 次后进入本会话熔断。

验证：

- 单测覆盖：尾部保留规则、摘要成功替换、边界消息存在、摘要失败不改历史、连续失败 3 次熔断。
- 使用假 provider 断言摘要请求没有工具能力。
- 运行：`python -m pytest tests/test_context_compactor.py tests/test_agent_runner.py`

依赖：任务 2、任务 3。

## 任务 5：Agent Loop 集成

步骤：

1. 在每次 provider 请求前调用上下文管理器。
2. 在收到 usage 事件后更新估算锚点。
3. 工具结果仍按现有流程先进入 session，下一次请求前统一轻量归档。
4. 确保 Plan Mode、权限系统、MCP 工具和未知工具限制保持原行为。
5. 给 TUI 输出简短压缩状态，不打印完整归档 JSON。

验证：

- 单测覆盖：普通聊天不压缩、工具调用后下一次请求前压缩、usage 被记录、现有 AgentRunner 行为不回退。
- 运行：`python -m pytest tests/test_agent_runner.py tests/test_tool_scheduler.py tests/test_mcp_tools.py`

依赖：任务 3、任务 4。

## 任务 6：手动触发和文档

步骤：

1. 在 TUI 增加 `/compact` 命令。
2. `/compact` 使用手动余量 `3000`，输出成功、无需压缩、失败或熔断状态。
3. 更新示例配置，展示 `context` 配置段。
4. 更新 README 当前边界，移除“不支持上下文压缩”的说法，并说明 `/compact`、归档路径和摘要边界。

验证：

- 单测覆盖：`/compact` 命令路径、手动余量、不同状态输出。
- 运行：`python -m pytest tests/test_tui.py tests/test_config.py`

依赖：任务 4、任务 5。

## 任务 7：全量验证和端到端验收

步骤：

1. 运行上下文管理相关单测。
2. 运行全量测试。
3. 运行格式检查。
4. 按 `checklist.md` 执行端到端场景：启动 MonkeyCode，输入真实请求，观察工具调用、压缩状态和最终回复。
5. 如果当前 Windows 环境没有 `tmux`，记录 `tmux -V` 原始错误，并使用 PowerShell/Python 等价 E2E 脚本补充验证。

验证：

- `python -m pytest tests/test_context_estimator.py tests/test_context_archiver.py tests/test_context_compactor.py`
- `python -m pytest`
- `git diff --check`
- 端到端输出能证明工具调用、归档、摘要或手动压缩至少一个完整路径可用。

依赖：任务 1-6。

## 建议提交点

1. 配置、估算和轻量归档。
2. 重量摘要和 Agent 集成。
3. `/compact`、文档、端到端验收。
