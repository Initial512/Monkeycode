# MonkeyCode 结构化系统提示与缓存阶段验收清单

## 必须运行的验证命令

- [ ] `python -m pytest tests/test_prompt_builder.py`
  - 通过标准：提示模块顺序、稳定前缀、可选模块、模块空行分隔和动态上下文分离测试全部通过。

- [ ] `python -m pytest tests/test_prompt_injection.py`
  - 通过标准：特殊标签注入、环境信息注入、Plan Mode full/medium/compact 频率和 `/do` 执行模式补充测试全部通过。

- [ ] `python -m pytest tests/test_cache_usage.py`
  - 通过标准：OpenAI cached token 字段、Anthropic cache creation/read 字段、字段缺失 unknown 路径测试全部通过。

- [ ] `python -m pytest tests/test_openai_provider.py tests/test_anthropic_provider.py`
  - 通过标准：Provider 请求中稳定提示、动态补充、工具定义、缓存控制和 usage 解析测试全部通过。

- [ ] `python -m pytest tests/test_agent_runner.py`
  - 通过标准：AgentRunner 会传入提示包，且纯聊天、多轮工具、工具失败恢复、Plan Mode 和 usage 事件回归全部通过。

- [ ] `python -m pytest tests/test_tui.py`
  - 通过标准：TUI 只消费事件，缓存摘要简洁显示，不输出 API key、完整请求体或完整系统提示。

- [ ] `python -m pytest`
  - 通过标准：整个测试套件通过，没有新增失败、挂起或真实 API 依赖。

- [ ] `tmux -V`
  - 通过标准：如果可用，记录版本并执行 tmux 端到端测试；如果不可用，记录原始错误并执行 PowerShell 替代端到端测试。

- [ ] `git status --short`
  - 通过标准：没有把真实 `config.yaml`、API key、认证头、临时输出文件或用户无关文件加入提交范围。

## 提示模块验收

- [ ] 固定模块顺序正确
  - 通过标准：渲染顺序为 identity、system_constraints、task_modes、action_execution、tool_usage、tone_style、text_output。

- [ ] 模块之间使用空行分隔
  - 通过标准：相邻模块之间有且只有清晰的空行分隔，不粘连成一段难读文本。

- [ ] 可选模块位于固定模块之后
  - 通过标准：custom_instructions、active_skills、long_term_memory 只在启用时渲染，并排在固定模块之后。

- [ ] 未启用可选模块不产生噪音
  - 通过标准：未启用时不出现空标题、占位文本、`None`、空列表或调试字样。

- [ ] 当前 `SYSTEM_PROMPT` 的有效规则已迁移
  - 通过标准：工具失败恢复、中文编辑内容识别、引用文本只使用引用内容等规则仍能在结构化提示中找到对应表达。

## 稳定与动态分离验收

- [ ] 稳定提示前缀可复现
  - 通过标准：相同固定模块和相同可选模块两次渲染出的 stable_system_text 完全一致。

- [ ] 动态上下文不污染稳定前缀
  - 场景：修改工作目录、平台、日期、当前模式或 iteration。
  - 通过标准：stable_system_text 不变，dynamic_system_messages 变化。

- [ ] 环境信息位于动态补充
  - 通过标准：当前工作目录、平台、日期、当前模式、工具摘要出现在动态补充中，不出现在稳定缓存前缀中。

- [ ] Provider 请求保持稳定内容在前
  - 通过标准：请求结构中稳定系统提示和稳定工具定义位于动态补充与对话历史之前。

- [ ] 对话历史不进入稳定提示
  - 通过标准：用户消息、assistant 回复、工具结果不会拼入 stable_system_text。

## 特殊标签注入验收

- [ ] 动态补充使用特殊标签
  - 通过标准：补充内容使用 `<monkeycode_context>` 或 `<monkeycode_instruction>` 等稳定标签。

- [ ] 补充指令不是用户消息
  - 通过标准：Provider 请求中补充指令以 system/developer 等价角色出现，不以 user 角色出现。

- [ ] 模型不应直接回答补充指令
  - 场景：动态补充只包含环境信息，没有真实用户问题。
  - 通过标准：测试或人工场景中模型不会把补充指令当成用户问题回答。

- [ ] 标签不泄露到普通 TUI 输出
  - 通过标准：除非开启调试，终端不会打印完整 `<monkeycode_context>` 或 `<monkeycode_instruction>` 内容。

## 模式注入验收

- [ ] `/plan` 首轮注入 full 规则
  - 通过标准：进入 Plan Mode 后第一轮动态补充包含完整计划模式规则。

- [ ] Plan Mode 后续普通轮次注入 compact
  - 通过标准：未达到重复间隔时，只注入精简提醒。

- [ ] Plan Mode 达到间隔注入 medium
  - 通过标准：达到默认每 3 个用户请求或每 4 个 Agent iteration 后，注入中等长度提醒。

- [ ] `/do` 后注入执行模式规则
  - 通过标准：切换执行模式后，动态补充说明完整工具集可用，同时仍强调修改前理解上下文。

- [ ] 模式补充不改变稳定前缀
  - 通过标准：从 plan 切到 execute 时，stable_system_text 不变。

## Provider 请求验收

- [ ] OpenAI 兼容 Provider 请求顺序正确
  - 通过标准：第一段为稳定系统提示，随后是动态补充，再后是对话历史。

- [ ] OpenAI 兼容 Provider 不强塞不兼容缓存字段
  - 通过标准：默认请求不因 `cache_control` 等非兼容字段报错。

- [ ] OpenAI 兼容 Provider 透传缓存相关配置
  - 通过标准：配置中出现 `prompt_cache_key` 或 `prompt_cache_retention` 时，请求体保留这些字段。

- [ ] Anthropic Provider 使用分块 system
  - 通过标准：稳定系统块和动态补充块可以在 system 中分开表示，顺序稳定。

- [ ] Anthropic 稳定块带缓存控制
  - 通过标准：支持缓存时，稳定系统块或工具定义带 `cache_control`，动态块不带。

- [ ] 不传提示包时旧路径仍可用
  - 通过标准：Provider 在没有 prompt_payload 时仍能使用默认提示，不破坏旧测试。

## 缓存 usage 验收

- [ ] OpenAI `prompt_tokens_details.cached_tokens` 可解析
  - 通过标准：CacheUsage.cached_tokens 等于对应字段值。

- [ ] OpenAI `input_tokens_details.cached_tokens` 可解析
  - 通过标准：兼容 Responses 风格或代理服务字段。

- [ ] OpenAI 扁平 `cached_tokens` 可解析
  - 通过标准：扁平字段也能进入统一 CacheUsage。

- [ ] Anthropic cache creation/read 可解析
  - 通过标准：`cache_creation_input_tokens` 和 `cache_read_input_tokens` 分别进入统一字段。

- [ ] 缓存字段缺失时返回 unknown
  - 通过标准：Provider 不返回缓存字段时流程不失败，CacheUsage.available 为 false 或等价 unknown 状态。

- [ ] usage 事件携带缓存摘要
  - 通过标准：AgentEvent 的 usage 或 metadata 中能读取统一缓存信息。

## 工具描述强化验收

- [ ] `read_file` 描述强调读取文件内容
  - 通过标准：导出的工具描述包含读取文件内容的使用场景。

- [ ] `find_files` 描述强调按模式定位文件
  - 通过标准：模型可从描述中知道找入口文件应优先用该工具。

- [ ] `search_code` 描述强调搜索内容和符号
  - 通过标准：描述中包含搜索文本、符号或代码内容的用途。

- [ ] `write_file` 描述强调覆盖风险
  - 通过标准：描述中明确它会创建或覆盖文件。

- [ ] `edit_file` 描述强调编辑前先读和唯一匹配
  - 通过标准：描述中明确建议先读目标文件，且 old_text 必须唯一匹配。

- [ ] `run_command` 描述强调工作区和错误字段
  - 通过标准：描述中明确命令在工作区执行，失败时看 stdout、stderr、exit_code。

- [ ] 工具 schema 不含内部调度字段
  - 通过标准：导出的 schema 不包含 `category`、`allowed_in_plan_mode`、`can_run_parallel`、`has_side_effects`。

## AgentRunner 回归验收

- [ ] AgentRunner 每轮传入提示包
  - 通过标准：测试 Provider 能观察到 prompt_payload 或等价提示结构。

- [ ] 纯聊天仍正常
  - 通过标准：不需要工具的问题仍流式输出自然语言回答。

- [ ] 多轮工具调用仍正常
  - 通过标准：工具结果回灌后模型能继续下一步，直到最终回答。

- [ ] 工具失败恢复仍正常
  - 通过标准：工具失败作为观察结果回灌，模型可调整策略。

- [ ] Plan Mode 工具限制仍正常
  - 通过标准：计划模式下副作用工具不执行。

- [ ] 当前工作区安全边界不变
  - 通过标准：文件访问和命令执行仍限制在当前工作区。

## TUI 输出验收

- [ ] 缓存摘要显示简洁
  - 通过标准：如显示缓存信息，只显示 cached tokens、cache read tokens 或 unknown 这类摘要。

- [ ] 不打印完整系统提示
  - 通过标准：终端输出中没有完整 stable_system_text 或完整动态补充内容。

- [ ] 不打印敏感信息
  - 通过标准：终端输出不包含 API key、Authorization header、x-api-key 或完整请求体。

- [ ] 现有命令保留
  - 通过标准：`/plan`、`/do`、`/cancel`、`/exit`、`/quit`、`exit`、`quit` 行为不回归。

## 人工对比场景

- [ ] 查项目入口
  - 场景：输入“帮我看看项目入口文件有什么”。
  - 通过标准：模型优先使用 `find_files` 和 `read_file`，最终输出入口文件相关总结。

- [ ] 编辑前先读
  - 场景：请求修改某个文件中的一句话。
  - 通过标准：模型先读取目标文件，再调用 `edit_file`。

- [ ] Plan Mode 禁止写入
  - 场景：输入 `/plan` 后请求制定修改方案。
  - 通过标准：只使用读类工具，不写文件、不改文件、不执行命令。

- [ ] 工具失败后恢复
  - 场景：请求读取不存在文件。
  - 通过标准：模型看到错误后改用查找文件、调整路径或解释失败。

- [ ] 缓存字段观测
  - 场景：连续两轮使用相同稳定提示前缀请求。
  - 通过标准：如果 Provider 返回缓存字段，能在 usage/cache 摘要或日志中看到 cached/read tokens；不返回时显示 unknown 且流程不失败。

## 端到端验收

- [ ] tmux 端到端测试
  - 前置：`tmux -V` 可用。
  - 场景：在 tmux 中启动 `python -m monkeycode`，输入 `/plan`、查入口请求、`/do` 和一个安全测试修改请求。
  - 通过标准：能观察到模式注入、工具调用、最终回答和新的 `You >` 提示。

- [ ] PowerShell 替代端到端测试
  - 前置：当前 Windows 环境没有可用 `tmux`。
  - 场景：用 PowerShell 管道、测试脚本或假 Provider 驱动 `python -m monkeycode`。
  - 通过标准：输出包含启动 banner、工具调用状态、模式切换、最终回答和缓存 usage 摘要或 unknown 状态；验收报告记录 `tmux` 不可用原始错误。

## 文档和提交前检查

- [ ] README 已更新
  - 通过标准：README 说明结构化系统提示、动态补充、缓存策略、缓存字段观测和本阶段边界。

- [ ] 不做事项已写清楚
  - 通过标准：README 或阶段文档明确本阶段不做项目指令加载、自动记忆、真实 MCP 和自动评估。

- [ ] 提交范围不包含真实密钥
  - 通过标准：待提交内容中没有真实 API key、认证头、`config.yaml` 或私人配置内容。

- [ ] 用户临时文件未被误处理
  - 通过标准：未跟踪的用户文件不会被删除、覆盖或误加入提交范围。

- [ ] 验收报告逐项给证据
  - 通过标准：完成开发后的回复列出测试命令、端到端结果、tmux 情况、缓存字段观测结果和未通过项。
