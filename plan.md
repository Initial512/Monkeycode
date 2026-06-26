# Hook 自动化规则系统 Plan

## 架构概览

Hook 系统作为一个独立的 `monkeycode.hooks` 子系统接入现有 Agent 生命周期，不把规则逻辑散落到 Agent、TUI、工具和 Prompt 模块里。核心结构是：

- `HookConfigLoader`：从 YAML 读取规则，集中校验，产出可执行的 `HookConfig` 和可诊断的 validation issues。
- `HookEngine`：接收生命周期事件和事件上下文，匹配规则，执行动作，收集 Prompt 注入结果和工具拦截决策。
- `HookMatcher`：提供 exact、negative、regex、glob 匹配语义，并抽取为权限规则和 Hook 条件都可复用的公共匹配能力。
- `HookActionRunner`：执行四类动作：shell command、prompt injection、HTTP request、subagent placeholder。
- 集成点：`cli` 负责加载配置，`tui` 负责会话级事件，`AgentRunner` 负责轮次/消息/Prompt/压缩事件，`ToolScheduler` 负责工具前后事件和拦截。

没有 Hook 配置时，`HookEngine` 使用空配置，现有对话、工具、Plan Mode、权限和 Skill 行为保持不变。

## 组件或模块划分

### `monkeycode/hooks/types.py`

定义 Hook 系统的纯数据类型：

- `HookEventName`：生命周期事件名枚举。
- `HookRule`：单条规则，包含 `id`、`event`、`condition`、`action`、`control`、`source_path`、`source_index`。
- `HookCondition`：条件组合，只允许 `all` 或 `any` 其中一种。
- `HookMatchClause`：单个字段匹配，包含 `field`、`match`、`value`、`negate`。
- `HookActionSpec`：动作声明，`type` 仅允许 `command`、`prompt`、`http`、`subagent`。
- `HookExecutionControl`：`once`、`background`、`timeout_seconds`。
- `HookEventContext`：事件上下文，提供字段路径读取能力。
- `HookActionResult`、`HookDispatchResult`、`HookToolDecision`：动作结果、事件派发结果和工具拦截决策。

### `monkeycode/hooks/config.py`

负责 YAML 规则加载和集中校验。

配置路径采用与现有 MCP/权限配置相近的分层方式：

- 用户级：`~/.monkeycode/hooks.yaml`
- 项目级：`<workspace>/monkeycode.hooks.yaml`
- 本地级：`<workspace>/.monkeycode/hooks.local.yaml`

执行顺序不提供显式优先级字段。本阶段采用稳定顺序：用户级、项目级、本地级；同一文件内按 YAML 顺序执行。非法 YAML 文件记录错误并整文件跳过；非法单条规则记录具体原因并跳过该规则，其它合法规则继续加载。

### `monkeycode/hooks/matcher.py`

抽取权限规则已有的 exact/glob 匹配能力，并补齐 Hook 需要的 regex 和 negative 语义。

匹配规则统一为：

- `match: exact`：字符串完全一致。
- `match: glob`：使用大小写敏感 glob。
- `match: regex`：使用 Python 正则表达式。
- `negate: true`：对上述任一匹配结果取反。

Hook 条件只支持一层 `all` 或一层 `any`，不支持嵌套组合，也不允许同一条规则同时声明 `all` 和 `any`。字段路径不存在时结果为不匹配，并写入诊断日志。

### `monkeycode/hooks/actions.py`

执行四种动作：

- `command`：复用现有 `run_command` 工具的安全执行路径，保留危险命令拦截、权限检查、workspace 约束、stdout/stderr/exit code/timeout 记录。
- `prompt`：把文本注入到指定生命周期位置。普通 Prompt 注入进入下一次模型请求可见的动态上下文；当 `target` 为 `tool_result` 且事件为 `tool.before` 时，该动作表示同步拦截原工具并把文本作为工具结果反馈给模型。
- `http`：使用同步 HTTP 请求执行声明式方法、URL、headers、body，记录状态码、响应摘要和失败原因；不做复杂认证、重试或流式响应。
- `subagent`：本阶段只返回可观察结果，内容明确说明真实 SubAgent 尚未接入，不启动真实子 Agent。

工具前拦截不新增第五种动作类型。它是 `prompt` 动作在 `tool.before` 事件上的特殊目标：`target: tool_result`。这样规则仍保持 `event + if + action` 三要素，动作类型也仍只有 spec 批准的四类。

### `monkeycode/hooks/engine.py`

运行时核心：

- 保存已加载规则和本进程内的 `once` 执行标记。
- 按事件名筛选规则，按稳定顺序匹配条件并执行动作。
- 管理 Prompt 注入缓冲区，供 `AgentRunner._dynamic_context_blocks()` 消费。
- 对 `tool.before` 返回 `HookToolDecision`，用于决定是否跳过原工具并合成 `ToolResult`。
- 捕获所有 Hook 自身异常，记录日志后继续主流程。
- 提供 `reload()` 接口给启动流程、测试和未来命令复用。

### `monkeycode/hooks/logging.py`

提供轻量日志和敏感字段脱敏：

- 日志包含事件名、规则 id、来源文件、动作类型、耗时和失败原因。
- 对 `Authorization`、`api_key`、`token`、`password`、`secret` 等字段做脱敏。
- 后台异步动作完成或失败时必须有日志输出。

### 现有模块接入

- `monkeycode/cli.py`：加载 Hook 配置，构造 `HookEngine`，触发 `system.config_loaded` 和 `system.hooks_loaded`。
- `monkeycode/tui.py`：触发 `session.started`、`session.ended`、`session.cleared`；如果现有恢复路径创建了带历史的会话，则触发 `session.resumed`。
- `monkeycode/agent.py`：触发 `turn.started`、`turn.completed`、`turn.error`、`message.user_received`、`message.assistant_completed`、`message.prompt_before_build`、`message.prompt_after_build`，并在构建 Prompt 时消费 Hook 注入块。
- `monkeycode/tool_scheduler.py`：在每个工具调用前触发 `tool.before`，在成功后触发 `tool.after`，在工具失败或权限拒绝后触发 `tool.error`。
- `monkeycode/context.py` 或 `AgentRunner.compact_now()`：触发 `system.context_before_compact` 和 `system.context_after_compact`。

## 核心接口

- `load_hook_config(workspace_root, user_path=None, project_path=None, local_path=None) -> HookConfig`
  加载并校验 YAML，返回合法规则和 validation issues。

- `HookEngine.dispatch(event_name, context) -> HookDispatchResult`
  通用事件派发入口。非工具拦截事件都走这一接口。

- `HookEngine.before_tool(tool_call, mode, turn_index, iteration) -> HookToolDecision`
  工具执行前入口。返回 allow 或 block；block 时携带拒绝原因和可直接写回模型的 `ToolResult` 信息。

- `HookEngine.consume_prompt_blocks(scope, turn_index, iteration) -> list[str]`
  `AgentRunner` 构建 Prompt 前消费待注入文本。默认的 Prompt 注入只进入下一次请求，避免同一文本无限叠加。

- `HookActionRunner.run(rule, context) -> HookActionResult`
  执行动作，统一处理同步、后台、超时、失败日志和结果摘要。

- `match_condition(condition, context) -> bool`
  条件匹配入口，字段缺失、类型不匹配、正则错误都不会抛到主流程。

## 核心数据结构

### HookRule

字段：

- `id`：规则标识。未声明时由来源文件和序号生成稳定 id。
- `event`：必填，必须是受支持事件名。
- `condition`：可选。为空表示事件触发即匹配。
- `action`：必填，必须是四类动作之一。
- `control`：可选，包含 `once`、`background`、`timeout_seconds`。
- `source_path` 和 `source_index`：用于日志、排序和错误定位。

### HookCondition

字段：

- `mode`：`all` 或 `any`。
- `clauses`：一组 `HookMatchClause`。

校验规则：

- 同一条件不能同时声明 `all` 和 `any`。
- 空条件等同无条件匹配。
- 条件中引用的字段路径按点号读取，例如 `tool.name`、`tool.arguments.command`、`message.text`、`mode`、`workspace_root`。

### HookActionSpec

字段：

- `type`：`command`、`prompt`、`http`、`subagent`。
- `payload`：动作自己的声明字段。
- `target`：仅 `prompt` 动作用于描述注入位置，支持 `next_prompt`、`session_context`、`turn_context`、`tool_result`。

`target: tool_result` 只允许在 `tool.before` 中使用，并且必须同步执行；如果同时声明 `background: true`，该规则校验失败。

### HookExecutionControl

字段：

- `once`：本进程生命周期内首次匹配后执行，后续匹配跳过；不做跨进程持久化。
- `background`：动作在后台线程执行，主流程不等待结果；拦截类动作不允许使用。
- `timeout_seconds`：动作超时。未声明时使用 Hook 系统默认值；非法值在加载期拒绝。

### HookEventContext

按事件提供上下文：

- 通用字段：`event.name`、`mode`、`workspace_root`、`cwd`、`session.id`、`turn.index`、`iteration`。
- 消息字段：`message.role`、`message.text`、`message.metadata`。
- Prompt 字段：`prompt.stable_system_text`、`prompt.dynamic_messages_count`、`prompt.tools`。
- 工具字段：`tool.id`、`tool.name`、`tool.arguments`、`tool.result.success`、`tool.result.error_type`、`tool.result.output`。
- 系统字段：`config.path`、`hooks.loaded_count`、`hooks.invalid_count`、`context.status`。

上下文里没有的字段不匹配，不中断事件派发。

## 模块交互和数据流

### 启动期

1. `cli` 先加载普通配置、权限、MCP、Skill 和工具注册表。
2. `load_hook_config()` 读取三层 Hook YAML，返回合法规则和错误列表。
3. `HookEngine` 持有规则、日志器、Prompt 缓冲区、后台执行器和共享安全执行能力。
4. `cli` 触发 `system.config_loaded` 与 `system.hooks_loaded`，事件上下文包含配置路径、合法规则数和非法规则数。
5. `HookEngine` 被传给 `tui` 和 `AgentRunner`。

### 会话、轮次和消息事件

1. TUI 创建或清空会话时派发会话级事件。
2. `AgentRunner.run_turn()` 在写入用户消息后派发 `message.user_received` 和 `turn.started`。
3. 构建模型请求前派发 `message.prompt_before_build`，随后消费 Hook Prompt 缓冲区并合入动态上下文。
4. Prompt 构建完成后派发 `message.prompt_after_build`，该事件产生的 Prompt 注入默认进入下一次模型请求。
5. 模型最终回复写入 session 后派发 `message.assistant_completed` 和 `turn.completed`。
6. provider error、stream error、取消以外的轮次异常统一派发 `turn.error` 后返回现有错误事件。

### 工具前拦截和工具后事件

1. `ToolScheduler._execute_or_reject()` 先派发 `tool.before`。
2. 如果没有拦截，继续走现有 Plan Mode 限制、schema 校验、权限授权和真实工具执行。
3. 如果 `tool.before` 返回 block，`ToolScheduler` 合成 `ToolResult(success=False, error_type="hook_intercepted", error_message=<reason>)`，不调用原工具。
4. 合成结果仍走现有 `tool_result` event 和 `session.add_tool_result()`，因此模型下一轮能看到拒绝原因并调整。
5. 真实工具成功后派发 `tool.after`；工具失败、权限拒绝、schema 错误、超时等派发 `tool.error`。

并行工具调用保持现有批处理策略。Hook 在每个 tool call 内部按稳定规则顺序执行；共享 Prompt 缓冲区和 `once` 标记使用锁保护。

### Prompt 注入数据流

`prompt` 动作写入 `HookPromptBuffer`：

- `next_prompt`：默认目标，只被下一次 `_dynamic_context_blocks()` 消费一次。
- `turn_context`：当前 turn 内可见，`turn.completed` 或 `turn.error` 后清理。
- `session_context`：当前 session 内可见，按规则 id 和内容去重，避免无限追加。
- `tool_result`：仅用于 `tool.before` 拦截，直接转成工具结果，不进入系统 Prompt。

`AgentRunner._dynamic_context_blocks()` 将 Skill active block 和 Hook prompt blocks 合并，但保持来源可区分。

### 后台和超时

同步动作在事件派发期间执行，必须遵守 `timeout_seconds`。后台动作提交到 HookEngine 内部线程池，主流程只记录“已提交”，动作完成或失败再写日志。拦截类动作必须同步，因为工具是否执行必须立即确定。

## 关键技术决策及理由

| 决策点 | 选择 | 理由 |
| --- | --- | --- |
| 子系统边界 | 新增 `monkeycode.hooks` | Hook 涉及配置、匹配、动作和生命周期，不适合塞进权限或工具模块。 |
| 匹配语义 | 抽出公共 matcher | spec 要求复用权限规则语义，抽公共层能避免权限和 Hook 两套匹配逻辑分叉。 |
| 条件组合 | 仅一层 `all` 或 `any` | 覆盖当前需求，同时保持 YAML 可读、校验简单、错误可诊断。 |
| 工具拦截位置 | `ToolScheduler` 前置派发 | Scheduler 已负责工具调用顺序、并发和结果回灌，是合成拒绝结果的最小侵入点。 |
| 拦截表达方式 | `prompt` 动作的 `target: tool_result` | 不增加第五种动作类型，同时满足“拒绝原因作为工具结果反馈给模型”。 |
| 权限关系 | Hook 不能绕过现有权限 | 未被 Hook 拦截的工具继续走原权限链；Hook 的 shell 动作也复用 `run_command` 安全路径。 |
| 规则顺序 | 来源层级 + 文件顺序 | spec 本阶段不做显式优先级，稳定顺序足够可预测。 |
| 多个拦截规则 | 第一条 block 规则生效 | 避免多个拒绝原因互相覆盖；该行为由稳定顺序保证可解释。 |
| `once` 标记 | 进程内内存集合 | spec 明确本阶段不做持久化；内存集合能满足当前验收。 |
| Prompt 去重 | 默认按规则 id 和内容去重 | 防止 session 级注入无限累积，符合非功能需求 N8。 |
| YAML 错误处理 | 记录并跳过，不抛出阻断启动 | Hook 自身失败不得中断 Agent 主流程。 |
| HTTP 动作 | 简单请求 + 摘要日志 | 满足通知/回调类场景，不引入认证流、重试和流式处理复杂度。 |
| SubAgent 动作 | 只返回“尚未接入真实运行”结果 | 严格遵守本阶段边界，给后续章节留下接口。 |

## 风险和回退方案

- 风险：Hook shell 动作可能绕过用户预期执行副作用。回退：shell 动作只复用现有 `run_command` 安全路径和权限判断；如果接入后发现风险过高，可以先禁用 `command` 动作加载，保留其它动作。

- 风险：Prompt 注入过多导致上下文膨胀或重复污染。回退：默认 `next_prompt` 一次消费，session/turn 级注入去重；必要时增加最大注入字符数并在日志中报告截断。

- 风险：`tool.before` 拦截和现有权限拒绝在用户体验上混淆。回退：拦截统一使用 `error_type="hook_intercepted"`，权限仍使用现有错误类型，模型和用户都能区分来源。

- 风险：后台动作异常静默丢失。回退：后台任务入口统一包裹日志，完成和失败都记录 rule id、event、action type、duration。

- 风险：正则条件写错导致运行时异常。回退：加载期预编译正则；失败的规则直接跳过并保留原始 pattern 供排查。

- 风险：公共 matcher 改动影响权限规则。回退：先用现有权限测试锁住行为，再新增 Hook matcher 测试；如果抽取导致回归，可保留权限现有入口，只共享底层纯函数。

- 风险：并行工具调用里的 Hook side effect 顺序不直观。回退：保证单个 tool call 内规则顺序稳定；涉及全局顺序的 Hook 建议配置在非并行工具或轮次事件上。本阶段不引入全局串行化以免拖慢只读工具批处理。

- 风险：Hook YAML 文件损坏后用户难以定位。回退：validation issue 必须包含来源文件、规则序号、字段路径和原始事件/动作类型；CLI/TUI 启动时输出简洁 warning。

- 风险：系统级 `session.resumed` 等事件当前触发入口较少。回退：事件枚举和派发接口完整保留；现有流程只在真实恢复入口出现时触发，不用伪造恢复事件。
