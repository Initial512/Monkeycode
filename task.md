# MonkeyCode 结构化系统提示与缓存阶段任务拆解

## 文件范围

本阶段预计新增或修改以下文件：

- `monkeycode/prompts.py`
- `monkeycode/prompting.py`
- `monkeycode/cache_usage.py`
- `monkeycode/agent.py`
- `monkeycode/events.py`
- `monkeycode/messages.py`
- `monkeycode/providers/base.py`
- `monkeycode/providers/openai.py`
- `monkeycode/providers/anthropic.py`
- `monkeycode/tools/base.py`
- `monkeycode/tools/registry.py`
- `monkeycode/tui.py`
- `tests/test_prompt_builder.py`
- `tests/test_prompt_injection.py`
- `tests/test_cache_usage.py`
- `tests/test_openai_provider.py`
- `tests/test_anthropic_provider.py`
- `tests/test_agent_runner.py`
- `tests/test_tui.py`
- `README.md`

如实现时发现现有模块更适合承载某个职责，可以在不扩大功能范围的前提下调整文件名，但必须保持 `spec.md` 和 `plan.md` 的行为边界不变。

## 任务 1：建立系统提示模块数据结构

步骤：

1. 新增提示模块结构，包含模块名、优先级、内容、是否稳定、是否可缓存、是否启用。
2. 定义七个固定模块：身份、系统约束、任务模式、动作执行、工具使用、语气风格、文本输出。
3. 定义三个可选模块入口：自定义指令、已激活 Skill、长期记忆。
4. 将当前 `SYSTEM_PROMPT` 的有效内容拆入对应模块。
5. 保证模块之间使用空行分隔，固定模块顺序稳定。

验证方式：

- 新增测试断言固定模块顺序为：identity、system_constraints、task_modes、action_execution、tool_usage、tone_style、text_output。
- 新增测试断言未启用的可选模块不会渲染空标题或占位噪音。
- 运行 `python -m pytest tests/test_prompt_builder.py`。

依赖关系：无。

## 任务 2：实现 PromptBuilder 和 PromptContext

步骤：

1. 新增 `PromptContext`，表达工作目录、平台、当前日期、当前模式、用户轮次、Agent iteration、可用工具摘要和会话状态。
2. 新增 `PromptBuilder`，根据固定模块、可选模块和 PromptContext 生成提示结果。
3. 输出结果中明确区分稳定系统提示和动态补充消息。
4. 保证相同稳定输入下生成完全一致的稳定前缀。
5. 保证工作目录、日期、平台、当前模式等动态变化不会改变稳定前缀。

验证方式：

- 测试相同稳定模块两次渲染得到相同稳定文本。
- 测试动态上下文变化只影响动态补充，不影响稳定前缀。
- 测试模块之间空行分隔。
- 运行 `python -m pytest tests/test_prompt_builder.py`。

依赖关系：依赖任务 1。

## 任务 3：实现运行时补充指令注入

步骤：

1. 新增带特殊标签的动态补充指令格式。
2. 标签使用稳定、明显、不易和用户输入冲突的形式，例如 `<monkeycode_context>` 和 `<monkeycode_instruction>`。
3. 环境信息通过补充指令注入，包括工作目录、平台、日期、当前模式和工具摘要。
4. 补充指令必须作为系统级上下文进入 Provider 请求，不能作为用户消息。
5. 补充指令不得进入稳定缓存前缀。

验证方式：

- 测试动态补充中包含特殊标签。
- 测试补充指令不出现在用户消息位置。
- 测试动态补充变化不改变稳定前缀。
- 运行 `python -m pytest tests/test_prompt_injection.py`。

依赖关系：依赖任务 2。

## 任务 4：实现模式注入频率策略

步骤：

1. 新增模式注入状态，记录当前模式、进入模式的用户轮次、最近完整注入轮次和最近中等注入轮次。
2. 实现 full、medium、compact 三种注入等级。
3. `/plan` 后首轮注入完整计划模式规则。
4. 默认每 3 个用户请求或每 4 个 Agent iteration 注入中等提醒。
5. 其余轮次只注入精简提醒。
6. `/do` 后注入执行模式规则，恢复完整工具集说明。

验证方式：

- 测试进入 Plan Mode 首轮为 full。
- 测试普通后续轮次为 compact。
- 测试达到间隔后为 medium。
- 测试 `/do` 后执行模式补充生效。
- 运行 `python -m pytest tests/test_prompt_injection.py tests/test_agent_runner.py`。

依赖关系：依赖任务 3。

## 任务 5：设计 ProviderPromptPayload 并接入 Provider

步骤：

1. 新增 Provider 可消费的提示包结构，包含稳定系统提示、动态系统补充、缓存标记信息和诊断信息。
2. 修改 Provider 接口，使其可接收提示包，同时保持旧调用兼容。
3. OpenAI 兼容 Provider 将稳定系统提示放在请求前部，动态补充放在稳定提示之后、对话历史之前。
4. Anthropic Provider 将系统提示从单字符串演进为可分块结构，支持稳定块和动态块分离。
5. Provider 不再直接依赖固定 `SYSTEM_PROMPT` 常量作为唯一系统提示来源。

验证方式：

- 更新 OpenAI Provider 测试，断言请求中稳定系统提示在动态补充之前。
- 更新 Anthropic Provider 测试，断言 system 块顺序正确。
- 测试不传提示包时旧路径仍可工作。
- 运行 `python -m pytest tests/test_openai_provider.py tests/test_anthropic_provider.py`。

依赖关系：依赖任务 2 和任务 3。

## 任务 6：实现缓存控制策略

步骤：

1. 为提示渲染结果标记哪些块是稳定且可缓存的。
2. Anthropic Provider 在支持时给稳定系统块或工具定义添加 `cache_control`。
3. OpenAI 兼容 Provider 默认采用稳定前缀策略，不强制加入不兼容字段。
4. 如果配置中透传了 `prompt_cache_key` 或 `prompt_cache_retention`，OpenAI 兼容 Provider 保持透传能力。
5. Provider 不支持显式缓存时不报错，保持稳定前缀顺序。

验证方式：

- 测试 Anthropic 请求中稳定块带缓存控制，动态块不带缓存控制。
- 测试 OpenAI 兼容请求不因缓存字段缺失失败。
- 测试稳定内容在动态内容之前。
- 运行 `python -m pytest tests/test_openai_provider.py tests/test_anthropic_provider.py`。

依赖关系：依赖任务 5。

## 任务 7：实现缓存 usage 解析

步骤：

1. 新增 `CacheUsage` 统一结构。
2. 新增缓存字段解析器。
3. OpenAI 兼容解析 `prompt_tokens_details.cached_tokens`、`input_tokens_details.cached_tokens` 和扁平 `cached_tokens`。
4. Anthropic 解析 `cache_creation_input_tokens` 和 `cache_read_input_tokens`。
5. 字段缺失时返回 unknown，不影响 Agent Loop。
6. 将解析结果挂到 usage 事件或 usage 元数据中。

验证方式：

- 测试 OpenAI 三种 cached token 路径。
- 测试 Anthropic cache creation/read 字段。
- 测试字段缺失返回 unknown。
- 测试 AgentRunner 收到无缓存字段 usage 时不失败。
- 运行 `python -m pytest tests/test_cache_usage.py tests/test_agent_runner.py`。

依赖关系：依赖任务 5。

## 任务 8：强化工具描述

步骤：

1. 在工具定义导出给 Provider 前增加描述增强逻辑。
2. `read_file` 描述强调用于读取文件内容。
3. `find_files` 描述强调用于按模式定位文件。
4. `search_code` 描述强调用于搜索内容和符号。
5. `write_file` 描述强调会创建或覆盖文件。
6. `edit_file` 描述强调编辑前应先读文件，并且必须唯一原文匹配。
7. `run_command` 描述强调命令在工作区执行，失败时根据 stdout、stderr、exit_code 调整。
8. 保持工具 schema 不混入内部调度字段。

验证方式：

- 测试导出的工具描述包含关键规则。
- 测试工具 schema 仍符合 Provider 预期。
- 运行 `python -m pytest tests/test_tools_executor.py tests/test_openai_provider.py tests/test_anthropic_provider.py`。

依赖关系：依赖现有工具注册中心，和任务 5 可并行。

## 任务 9：AgentRunner 接入 PromptBuilder

步骤：

1. AgentRunner 每轮调用 Provider 前构造 PromptContext。
2. AgentRunner 将当前模式、用户轮次、Agent iteration、工作目录和工具摘要传给 PromptBuilder。
3. AgentRunner 把 PromptRenderResult 传给 Provider。
4. AgentRunner 继续保留现有 Agent Loop、工具执行、Plan Mode 和错误恢复行为。
5. usage 事件中带上缓存解析结果。

验证方式：

- 测试 AgentRunner 会向 Provider 传入提示包。
- 测试 Plan Mode 下提示包包含模式补充。
- 测试多轮工具调用仍正常继续。
- 测试工具失败恢复仍正常。
- 运行 `python -m pytest tests/test_agent_runner.py tests/test_prompt_injection.py`。

依赖关系：依赖任务 2、任务 4、任务 5、任务 7。

## 任务 10：TUI 接入缓存摘要与保持输出安全

步骤：

1. TUI 继续只消费 AgentEvent，不直接拼装提示。
2. TUI 可显示简洁缓存摘要，例如 cached tokens 或 cache read tokens。
3. TUI 不打印完整系统提示、完整请求体、API key 或认证头。
4. 错误输出保持简洁，不泄露敏感配置。
5. 保留当前启动 banner、`/plan`、`/do`、`/cancel`、退出命令行为。

验证方式：

- 测试 usage/cache 事件显示简洁摘要。
- 测试输出不包含 API key。
- 测试 TUI 不打印完整系统提示。
- 运行 `python -m pytest tests/test_tui.py`。

依赖关系：依赖任务 7 和任务 9。

## 任务 11：更新文档和人工对比场景

步骤：

1. 更新 README，说明结构化系统提示、动态补充、缓存策略和模式注入。
2. 在文档中说明 OpenAI 和 Anthropic 缓存字段的观测方式。
3. 准备人工对比场景：查入口、编辑前先读、Plan Mode 禁止写入、工具失败恢复、缓存字段观测。
4. 记录本阶段不做项目指令文件加载、自动记忆、真实 MCP 和自动评估。

验证方式：

- 人工检查 README 与实现一致。
- 对照人工场景能复现实验步骤。
- 运行 `python -m pytest`。

依赖关系：依赖任务 1 至任务 10。

## 任务 12：回归测试和端到端验收

步骤：

1. 运行完整测试套件。
2. 检查 `tmux -V` 是否可用。
3. 如果 tmux 可用，按 AGENTS.md 启动 MonkeyCode 做真实端到端测试。
4. 如果 tmux 不可用，记录原始错误，并使用 PowerShell 替代端到端测试。
5. 检查 `git status --short`，确认没有误加入真实配置、API key、临时输出文件或用户无关文件。

验证方式：

- `python -m pytest` 通过。
- `tmux -V` 结果被记录。
- tmux 或 PowerShell 端到端验证包含工具调用、模式注入和缓存 usage 观测。
- `git status --short` 确认提交范围安全。

依赖关系：依赖任务 1 至任务 11。

## 建议提交点

1. 提交点一：PromptModule、PromptBuilder、PromptContext 和动态注入。
2. 提交点二：ProviderPromptPayload、Provider 请求适配和缓存控制。
3. 提交点三：CacheUsageParser、usage 事件和 TUI 摘要。
4. 提交点四：工具描述增强、AgentRunner 接入和回归测试。
5. 提交点五：README、人工对比场景和端到端验收。
