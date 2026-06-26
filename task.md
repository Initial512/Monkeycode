# Hook 自动化规则系统 Tasks

## 文件清单

| 操作 | 文件 | 职责 |
| --- | --- | --- |
| 新建 | `monkeycode/hooks/__init__.py` | 导出 Hook 子系统公开类型和加载入口 |
| 新建 | `monkeycode/hooks/types.py` | Hook 事件、规则、条件、动作、执行控制、派发结果的数据结构 |
| 新建 | `monkeycode/hooks/matcher.py` | exact、glob、regex、negative 条件匹配与字段路径读取 |
| 新建 | `monkeycode/hooks/config.py` | 三层 YAML 配置加载、规则解析、集中校验、validation issues |
| 新建 | `monkeycode/hooks/logging.py` | Hook 日志、敏感字段脱敏、后台任务结果记录 |
| 新建 | `monkeycode/hooks/actions.py` | command、prompt、http、subagent 四类动作执行 |
| 新建 | `monkeycode/hooks/engine.py` | HookEngine、once 标记、Prompt 缓冲区、事件派发、工具拦截决策 |
| 修改 | `monkeycode/permissions.py` | 复用 Hook matcher 的 exact/glob 基础能力，保持现有权限行为不变 |
| 修改 | `monkeycode/tool_scheduler.py` | 接入 `tool.before`、`tool.after`、`tool.error`，支持拦截合成 `ToolResult` |
| 修改 | `monkeycode/agent.py` | 接入轮次级、消息级、Prompt 构建前后和上下文压缩事件 |
| 修改 | `monkeycode/tui.py` | 接入会话开始、结束、清空、恢复事件 |
| 修改 | `monkeycode/cli.py` | 启动期加载 Hook 配置，构造并传递 HookEngine |
| 修改 | `monkeycode/context.py` | 如压缩入口更适合放在 ContextManager，则接入压缩前后事件 |
| 修改 | `README.md` | 增加 Hook YAML 配置、事件名、动作类型和拦截示例 |
| 新建 | `tests/test_hooks_matcher.py` | 条件匹配单测 |
| 新建 | `tests/test_hooks_config.py` | YAML 加载和校验单测 |
| 新建 | `tests/test_hooks_actions.py` | 动作执行、超时、HTTP、subagent 占位、脱敏日志单测 |
| 新建 | `tests/test_hooks_engine.py` | dispatch、once、Prompt buffer、background、失败容错单测 |
| 新建 | `tests/test_hooks_integration.py` | Agent、ToolScheduler、Prompt 注入、工具拦截集成测试 |

## T1: Hook 数据结构和事件名

**文件**：`monkeycode/hooks/types.py`、`monkeycode/hooks/__init__.py`

**依赖**：无

**步骤**：

1. 定义支持的事件名常量或枚举，覆盖 `session.started`、`session.ended`、`session.resumed`、`session.cleared`、`turn.started`、`turn.completed`、`turn.error`、`message.user_received`、`message.assistant_completed`、`message.prompt_before_build`、`message.prompt_after_build`、`tool.before`、`tool.after`、`tool.error`、`system.config_loaded`、`system.hooks_loaded`、`system.context_before_compact`、`system.context_after_compact`。
2. 定义 `HookRule`、`HookCondition`、`HookMatchClause`、`HookActionSpec`、`HookExecutionControl`、`HookEventContext`。
3. 定义 `HookActionResult`、`HookDispatchResult`、`HookToolDecision`，其中 `HookToolDecision` 提供 allow/block 两类结果。
4. `HookEventContext` 提供只读字段映射，后续 matcher 使用点号路径读取。
5. `__init__.py` 导出本任务新增的公开类型。

**验证**：运行 `python -c "from monkeycode.hooks import HookRule, HookEventContext, HookToolDecision"`，导入成功。

## T2: 条件匹配器和权限匹配复用

**文件**：`monkeycode/hooks/matcher.py`、`monkeycode/permissions.py`、`tests/test_hooks_matcher.py`、必要时更新 `tests/test_permissions.py`

**依赖**：T1

**步骤**：

1. 实现字段路径读取：支持从 dict、dataclass、普通对象中读取 `tool.arguments.command` 这类点号路径。
2. 实现 `exact`、`glob`、`regex` 三种正向匹配。
3. 实现 `negate: true` 的反向匹配语义。
4. 实现 `match_condition(condition, context)`，只允许 `all` 或 `any`，字段缺失按不匹配处理。
5. 从 `permissions.py` 中抽取或改用共享的 exact/glob 匹配纯函数，确保权限规则原有精确和 glob 行为不变。
6. 增加 matcher 单测覆盖 exact、glob、regex、negative、字段缺失、all、any。
7. 补跑现有权限测试，确认权限行为没有回归。

**验证**：运行 `python -m pytest tests/test_hooks_matcher.py tests/test_permissions.py tests/test_permission_rules.py -v`。

## T3: YAML 配置加载和集中校验

**文件**：`monkeycode/hooks/config.py`、`tests/test_hooks_config.py`

**依赖**：T1, T2

**步骤**：

1. 实现默认路径：`~/.monkeycode/hooks.yaml`、`<workspace>/monkeycode.hooks.yaml`、`<workspace>/.monkeycode/hooks.local.yaml`。
2. 解析顶层 `hooks:` 列表；空文件、缺失文件和空列表都返回空配置。
3. 校验每条规则必须包含 `event` 和 `action`。
4. 校验事件名在 T1 支持列表内，动作类型只允许 `command`、`prompt`、`http`、`subagent`。
5. 校验 `if` 中不能同时声明 `all` 和 `any`，正则必须能预编译，字段名和 match 类型必须合法。
6. 校验 `control.once`、`control.background`、`control.timeout_seconds` 的类型和值。
7. 校验 `prompt` 动作的 `target: tool_result` 只允许用于 `tool.before`，且不允许 `background: true`。
8. 单条规则失败时记录 validation issue 并跳过，其它规则继续加载。
9. 整个 YAML 文件无法读取或无法解析时记录文件级 validation issue，并继续加载其它层级。
10. 保持规则顺序为用户级、项目级、本地级，同一文件内按声明顺序。

**验证**：运行 `python -m pytest tests/test_hooks_config.py -v`，覆盖合法规则、缺字段、非法事件、非法动作、all/any 混用、异步拦截非法、坏正则、三层加载顺序。

## T4: Hook 日志和敏感字段脱敏

**文件**：`monkeycode/hooks/logging.py`、`tests/test_hooks_actions.py`

**依赖**：T1

**步骤**：

1. 实现统一日志函数，记录 event、rule id、source path、action type、duration、status、reason。
2. 实现递归脱敏，对 `Authorization`、`api_key`、`token`、`password`、`secret` 等 key 的值替换为 `***REDACTED***`。
3. 提供后台动作完成/失败的日志入口。
4. 日志异常本身不得向外抛出。

**验证**：运行 `python -m pytest tests/test_hooks_actions.py -k redaction -v`，确认敏感值不会出现在日志文本中。

## T5: command、prompt、subagent 动作执行

**文件**：`monkeycode/hooks/actions.py`、`tests/test_hooks_actions.py`

**依赖**：T1, T4

**步骤**：

1. 实现 `prompt` 动作：读取 `content` 和 `target`，生成 `HookActionResult`；`target` 默认 `next_prompt`。
2. 实现 `prompt target: tool_result`：返回可被 `HookEngine` 转换为工具拦截的结果，要求拒绝原因可读。
3. 实现 `subagent` 动作：不启动真实子 Agent，只返回明确的“尚未接入真实运行”结果。
4. 实现 `command` 动作：复用现有 `run_command` 工具执行声明式命令，保留 stdout、stderr、exit code、timeout、duration。
5. `command` 动作失败、超时或抛异常时返回失败动作结果，但不抛出到 Agent 主流程。

**验证**：运行 `python -m pytest tests/test_hooks_actions.py -k "prompt or subagent or command" -v`，覆盖普通注入、工具拦截结果、命令成功、命令失败、命令超时。

## T6: HTTP 动作执行

**文件**：`monkeycode/hooks/actions.py`、`tests/test_hooks_actions.py`

**依赖**：T5

**步骤**：

1. 使用标准库或项目已有 HTTP 客户端实现同步 HTTP 请求。
2. 支持声明 `method`、`url`、`headers`、`body`。
3. 记录响应状态码、响应摘要和失败原因。
4. 不实现复杂认证、重试策略、流式响应。
5. HTTP 异常返回失败动作结果，不中断主流程。

**验证**：运行 `python -m pytest tests/test_hooks_actions.py -k http -v`，用本地测试 HTTP 服务验证请求到达和状态码记录。

## T7: HookEngine、once、Prompt 缓冲区和后台执行

**文件**：`monkeycode/hooks/engine.py`、`tests/test_hooks_engine.py`

**依赖**：T1-T6

**步骤**：

1. 实现 `HookEngine.dispatch(event_name, context)`，按事件名筛选规则，按稳定顺序匹配并执行动作。
2. 实现 `HookEngine.before_tool(...)`，对 `tool.before` 返回 allow 或 block。
3. 实现进程内 `once` 标记，同一规则首次匹配后执行，后续匹配跳过。
4. 实现 `HookPromptBuffer`，支持 `next_prompt`、`turn_context`、`session_context`、`tool_result` 四类目标。
5. 实现 `consume_prompt_blocks(...)`，默认 `next_prompt` 一次消费，session/turn 目标按生命周期清理。
6. 实现 `background` 执行：提交后台线程池，主流程不等待，完成/失败写日志。
7. Hook 动作自身异常必须被捕获并记录，`dispatch` 不向调用方抛出。

**验证**：运行 `python -m pytest tests/test_hooks_engine.py -v`，覆盖无条件匹配、条件不匹配、once、Prompt 消费、session 去重、后台不阻塞、动作异常容错、工具拦截决策。

## T8: ToolScheduler 工具生命周期接线

**文件**：`monkeycode/tool_scheduler.py`、`tests/test_hooks_integration.py`、必要时更新 `tests/test_tool_scheduler.py`

**依赖**：T7

**步骤**：

1. `ToolScheduler` 构造参数增加可选 `hook_engine`，默认 `None` 或空 HookEngine 时行为保持不变。
2. `_execute_or_reject()` 开头触发 `tool.before`。
3. 如果 `tool.before` 返回 block，合成 `ToolResult(success=False, error_type="hook_intercepted", error_message=<reason>)`，不调用原工具。
4. 非拦截规则执行后，原工具继续走现有 Plan Mode、schema、权限和真实执行流程。
5. 工具结果成功时触发 `tool.after`。
6. 工具结果失败、权限拒绝、schema 错误、超时、未知工具等触发 `tool.error`。
7. 并行工具批处理保持现有行为；每个 tool call 内部 Hook 顺序稳定。

**验证**：运行 `python -m pytest tests/test_hooks_integration.py -k tool -v tests/test_tool_scheduler.py -v`，确认拦截时原工具未执行，非拦截时原工具执行，失败结果能触发 `tool.error`。

## T9: AgentRunner 轮次、消息和 Prompt 事件接线

**文件**：`monkeycode/agent.py`、`tests/test_hooks_integration.py`、必要时更新 `tests/test_agent_runner.py`

**依赖**：T7, T8

**步骤**：

1. `AgentRunner` 构造参数增加可选 `hook_engine`。
2. 用户消息写入 session 后派发 `message.user_received`。
3. 每轮开始派发 `turn.started`，模型最终回复完成派发 `message.assistant_completed` 和 `turn.completed`。
4. provider error、stream error、其它轮次错误路径派发 `turn.error`，再保持现有错误事件行为。
5. `_prompt_payload()` 构建前派发 `message.prompt_before_build`。
6. `_dynamic_context_blocks()` 合并 Skill active block 和 Hook prompt blocks，确保 Hook 注入内容可被下一次模型请求观察。
7. Prompt 构建完成后派发 `message.prompt_after_build`，该事件产生的 `next_prompt` 注入进入下一次请求。
8. `ToolScheduler` 创建时传入同一个 HookEngine。

**验证**：运行 `python -m pytest tests/test_hooks_integration.py -k "agent or prompt" -v tests/test_agent_runner.py -v`，确认 Prompt 注入出现在 provider 收到的动态系统消息中，且无 Hook 配置时现有 Agent 测试不变。

## T10: CLI、TUI、系统和上下文事件接线

**文件**：`monkeycode/cli.py`、`monkeycode/tui.py`、`monkeycode/context.py` 或 `monkeycode/agent.py`、`tests/test_hooks_integration.py`、必要时更新 `tests/test_cli.py`、`tests/test_tui.py`

**依赖**：T3, T7, T9

**步骤**：

1. `cli` 启动时调用 `load_hook_config(workspace_root)`。
2. 构造 `HookEngine` 并传给 `AgentRunner` 与 TUI。
3. 启动期派发 `system.config_loaded` 和 `system.hooks_loaded`，上下文包含配置路径、合法规则数、非法规则数。
4. TUI 会话创建时派发 `session.started`。
5. TUI 会话结束或退出时派发 `session.ended`。
6. `/clear` 或等价清空路径派发 `session.cleared`。
7. 如果现有恢复会话路径可识别，恢复时派发 `session.resumed`；没有真实恢复入口时不伪造事件。
8. 上下文压缩前后派发 `system.context_before_compact` 和 `system.context_after_compact`。

**验证**：运行 `python -m pytest tests/test_hooks_integration.py -k "session or system or context" -v tests/test_cli.py tests/test_tui.py -v`。

## T11: 无配置回归和失败容错测试

**文件**：`tests/test_hooks_integration.py`、必要时更新现有回归测试

**依赖**：T8-T10

**步骤**：

1. 增加无 Hook 配置的 Agent 对话测试，确认工具定义、Plan Mode、权限行为不变。
2. 增加非法 Hook YAML 测试，确认系统报告 validation issue，但 Agent 仍能启动并对话。
3. 增加 Hook 动作抛异常测试，确认当前对话、工具执行或消息处理继续运行。
4. 增加后台动作失败测试，确认失败可在日志中观察。
5. 增加敏感 HTTP header 日志测试，确认不泄露 `Authorization`。

**验证**：运行 `python -m pytest tests/test_hooks_integration.py -v`。

## T12: README 文档和示例配置

**文件**：`README.md`

**依赖**：T3, T7-T10

**步骤**：

1. 增加 Hook 配置位置说明：`~/.monkeycode/hooks.yaml`、`monkeycode.hooks.yaml`、`.monkeycode/hooks.local.yaml`。
2. 列出支持事件名。
3. 列出条件匹配写法：`exact`、`glob`、`regex`、`negate`、`all`、`any`。
4. 列出四类动作字段：`command`、`prompt`、`http`、`subagent`。
5. 增加 `tool.before` 拦截 `run_command` 特定参数的 YAML 示例。
6. 增加 Prompt 注入、HTTP 通知、once、background、timeout 示例。
7. 明确本阶段边界：SubAgent 只占位，once 不持久化，无显式优先级。

**验证**：运行 `python -m pytest tests/test_hooks_config.py -v`，确保 README 示例中的 YAML 片段可被测试复制后解析。

## T13: 全量测试和静态检查

**文件**：无

**依赖**：T1-T12

**步骤**：

1. 运行 Hook 相关测试。
2. 运行现有权限、工具调度、Agent、Prompt、CLI、TUI 测试。
3. 运行全量测试套件。
4. 运行项目现有 lint 或格式检查命令；如果项目没有统一 lint 命令，至少运行 `python -m pytest` 和 `git diff --check`。
5. 修复所有与本任务相关的失败；遇到既有无关失败时记录清楚，不扩大修改范围。

**验证**：

- `python -m pytest tests/test_hooks_matcher.py tests/test_hooks_config.py tests/test_hooks_actions.py tests/test_hooks_engine.py tests/test_hooks_integration.py -v`
- `python -m pytest`
- `git diff --check`

## T14: 端到端验收准备和手动流程

**文件**：无

**依赖**：T13

**步骤**：

1. 在临时工作区写入一个 `monkeycode.hooks.yaml`，包含：Prompt 注入、shell command、HTTP、subagent 占位、once、background、tool.before 拦截。
2. 启动本地测试 HTTP 服务，用于观察 HTTP Hook 请求。
3. 启动 MonkeyCode。
4. 输入一段真实对话请求，让模型调用一个会被拦截的工具参数，观察模型收到 `hook_intercepted` 结果后是否调整。
5. 输入一段不会被拦截的真实请求，观察工具正常执行且 `tool.after` Hook 可见。
6. 触发 Prompt 注入场景，观察下一次模型请求能看到注入文本。
7. 触发一次上下文压缩或使用现有压缩入口，观察压缩前后事件。
8. 对照后续 `checklist.md` 逐项验收。

**验证**：保留命令输出、日志片段、MonkeyCode 对话现象，供最终验收报告引用。

## 依赖关系

```text
T1
-> T2
-> T3
-> T4
-> T5
-> T6
-> T7
-> T8
-> T9
-> T10
-> T11
-> T12
-> T13
-> T14
```

可并行点：

- T3 和 T4 在 T1、T2 完成后可以并行。
- T5 和 T6 可以在 T4 后分开实现，但合入 T7 前都要完成。
- T12 可在 T8-T10 接线稳定后与 T11 并行。

## 建议提交点

1. T1-T4 完成后提交：Hook 基础类型、匹配、配置和日志。
2. T5-T7 完成后提交：动作执行和 HookEngine。
3. T8-T10 完成后提交：Agent、ToolScheduler、CLI、TUI 生命周期接线。
4. T11-T14 完成后提交：测试、文档和端到端验收。
