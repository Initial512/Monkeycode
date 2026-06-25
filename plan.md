# MonkeyCode 结构化系统提示与缓存阶段技术设计

## 架构概览

本阶段把当前单个 `SYSTEM_PROMPT` 字符串替换为一套结构化提示构建流程。目标架构如下：

1. Prompt 模块负责维护稳定系统提示模块、可选模块、动态环境补充和模式补充。
2. AgentRunner 在每轮请求前根据当前会话模式、迭代轮次和环境上下文请求 Prompt 模块生成提示包。
3. Provider 不再直接读取固定字符串，而是接收 Prompt 模块生成的 ProviderPromptPayload。
4. Provider 根据协议能力把稳定系统提示、工具定义和动态补充内容映射到各自 API 请求格式。
5. Provider 解析 usage 中的缓存字段，并通过现有 `usage` 事件或扩展后的 usage 元数据传给 AgentRunner/TUI。
6. TUI 只显示简洁缓存状态或调试摘要，不直接参与提示拼装。

设计核心是把提示内容分成三层：

- 稳定层：固定系统提示模块、工具描述强化、可选但稳定的扩展模块。
- 动态系统层：环境信息、当前模式、轮次提醒、临时系统补充。
- 对话层：用户消息、assistant 消息、工具调用和工具结果。

稳定层尽量保持字节级一致，动态系统层和对话层放在后面，减少缓存前缀被打破的概率。

## 模块划分

### PromptModule

职责：

- 表示一段可拼装的提示模块。
- 携带模块名称、优先级、内容、稳定性和是否允许缓存。
- 支持固定模块和可选模块统一排序。

固定模块按以下顺序排列：

1. identity
2. system_constraints
3. task_modes
4. action_execution
5. tool_usage
6. tone_style
7. text_output

可选模块排在固定模块之后：

1. custom_instructions
2. active_skills
3. long_term_memory

### PromptBuilder

职责：

- 接收 PromptContext，输出 PromptRenderResult。
- 渲染稳定系统提示前缀。
- 渲染动态补充指令。
- 渲染模式补充指令。
- 确保模块之间空行分隔。
- 保证相同稳定输入产生相同稳定输出。

PromptBuilder 不负责：

- 读取真实项目指令文件。
- 查询长期记忆。
- 调用 Provider。
- 打印 TUI 输出。

### PromptContext

职责：

- 描述构建提示所需的动态上下文。
- 包括工作目录、平台、当前日期、当前模式、Agent 迭代轮次、用户请求轮次、可用工具摘要和会话级注入状态。

PromptContext 中的信息默认不进入稳定缓存前缀。

### DynamicInstructionInjector

职责：

- 生成带特殊标签的系统级补充指令。
- 根据模式和轮次决定注入完整规则、中等规则或精简提醒。
- 维护注入频率策略，不让长模式说明每轮重复。

建议标签：

```text
<monkeycode_context type="runtime">
...
</monkeycode_context>
```

```text
<monkeycode_instruction type="mode" mode="plan">
...
</monkeycode_instruction>
```

这些标签只作为模型上下文，不作为用户消息内容展示。

### PromptRenderResult

职责：

- 承载 PromptBuilder 的结果。
- 区分 stable_system_text、dynamic_system_messages、cacheable_blocks 和 diagnostics。
- 供 Provider 按协议转换。

### ProviderPromptPayload

职责：

- 表示 Provider 层可消费的提示结构。
- 保留稳定内容在前、动态内容在后、对话历史最后的顺序。
- 允许 Provider 按自身协议选择显式缓存或自动缓存降级。

### CacheUsage

职责：

- 统一不同 Provider 返回的缓存命中信息。
- 支持 OpenAI 兼容字段和 Anthropic 字段。
- 字段缺失时返回 unknown，而不是抛错。

### Tool Description Enhancer

职责：

- 在工具定义导出给 Provider 前补充工具使用规则。
- 把关键规则放到工具描述中，例如：
  - 读文件优先用 `read_file`
  - 查文件优先用 `find_files`
  - 搜内容优先用 `search_code`
  - 编辑前必须先读取目标文件
  - `edit_file` 必须唯一原文匹配
  - `run_command` 失败后根据结构化错误调整

该模块只强化描述，不改变工具执行权限。

## 核心接口

### PromptBuilder

建议接口：

```text
build(context, optional_modules=None) -> PromptRenderResult
```

输入：

- 当前工作目录
- 当前平台
- 当前日期
- 当前 AgentMode
- 当前 turn index
- 当前 iteration
- 可用工具摘要
- 模式注入状态
- 可选模块内容

输出：

- stable_system_text
- dynamic_system_messages
- module_order
- cacheable_blocks
- diagnostics

### DynamicInstructionInjector

建议接口：

```text
render(context, injection_state) -> DynamicInstruction
```

输出分级：

- full：进入模式首轮或达到重复间隔。
- medium：需要提醒但不必完整展开。
- compact：普通轮次只给短提醒。

默认策略：

- 模式切换后的首轮使用 full。
- 每 4 个 Agent 迭代或每 3 个用户请求重复 medium。
- 其他轮次使用 compact。

### Provider

现有接口建议演进为：

```text
stream_chat(messages, tools=None, *, allow_tool_calls=True, prompt_payload=None)
```

兼容策略：

- `prompt_payload` 为空时，使用默认 PromptBuilder 结果。
- 旧测试或旧调用仍可工作。
- Provider 内部不再直接依赖固定 `SYSTEM_PROMPT`。

### CacheUsageParser

建议接口：

```text
parse_cache_usage(provider_name, usage) -> CacheUsage
```

OpenAI 兼容识别：

- `usage.prompt_tokens_details.cached_tokens`
- `usage.input_tokens_details.cached_tokens`
- 兼容扁平或代理服务返回的 `cached_tokens`

Anthropic 识别：

- `cache_creation_input_tokens`
- `cache_read_input_tokens`
- 兼容嵌套 usage 中同名字段

## 核心数据结构

### PromptModule

字段：

- `name`
- `priority`
- `content`
- `stable`
- `cacheable`
- `enabled`

### PromptContext

字段：

- `workspace_root`
- `platform`
- `current_date`
- `mode`
- `turn_index`
- `iteration`
- `available_tools`
- `tool_policy_summary`
- `session_flags`

### PromptRenderResult

字段：

- `stable_system_text`
- `dynamic_system_messages`
- `module_order`
- `cacheable_blocks`
- `diagnostics`

### DynamicInstruction

字段：

- `tag`
- `kind`
- `mode`
- `level`
- `content`
- `stable = false`

### CacheUsage

字段：

- `provider`
- `available`
- `cache_read_tokens`
- `cache_creation_tokens`
- `cached_tokens`
- `raw_usage`

## 数据流

### 普通聊天路径

1. TUI 读取用户输入。
2. AgentRunner 构造 PromptContext。
3. PromptBuilder 渲染稳定系统提示和动态补充。
4. Provider 把提示包转换为 API 请求。
5. 模型流式返回文本。
6. Provider 解析 usage 和缓存字段。
7. AgentRunner 产出文本和 usage 事件。
8. TUI 显示文本，必要时显示简洁缓存摘要。

### 工具调用路径

1. AgentRunner 获取当前模式下可用工具。
2. Tool Description Enhancer 强化工具描述。
3. PromptBuilder 渲染稳定系统提示，强调跨工具通用规则。
4. Provider 把工具定义放在稳定前缀区域。
5. 模型请求工具。
6. ToolScheduler 执行工具并回灌结果。
7. 下一轮重复 PromptBuilder，但稳定提示和工具描述保持一致。

### Plan Mode 路径

1. 用户输入 `/plan`。
2. TUI 切换 mode 为 plan。
3. AgentRunner 首轮构造 PromptContext 时标记 mode changed。
4. DynamicInstructionInjector 注入 full 计划模式规则。
5. Provider 只接收读类工具，或 ToolScheduler 拒绝副作用工具。
6. 后续轮次按注入频率切换 medium 或 compact。
7. 用户输入 `/do` 后切换回 execute，注入执行模式补充。

### 缓存验证路径

1. Provider 接收 PromptRenderResult。
2. 支持显式缓存的 Provider 给稳定系统提示或工具描述添加缓存标记。
3. Provider 流式处理完成后解析 usage。
4. CacheUsageParser 统一缓存字段。
5. AgentRunner 通过 usage 事件携带 CacheUsage。
6. 测试和人工验收读取缓存字段，判断是否有命中或字段不可用。

## Provider 适配设计

### OpenAI 兼容 Provider

请求构造：

- 稳定系统提示放在第一条 system message。
- 动态补充指令作为后续 system/developer 等价消息；如果兼容后端只支持 system/user/assistant，则追加为 system message。
- 对话历史保持在动态补充之后。
- 工具定义保持稳定顺序。

缓存策略：

- OpenAI 兼容接口主要依赖自动缓存和稳定前缀。
- 若配置显式提供 `prompt_cache_key` 或 `prompt_cache_retention`，Provider 透传到请求。
- 不把动态环境信息放到第一条稳定 system message 中。

usage 解析：

- 优先读取 `prompt_tokens_details.cached_tokens`。
- 兼容读取 `input_tokens_details.cached_tokens`。
- 字段不存在时返回 unknown。

### Anthropic Provider

请求构造：

- `system` 使用 content block 数组，而不是单个字符串时，可以把稳定系统提示块和动态补充块分开。
- 稳定系统提示块可添加 `cache_control: {"type": "ephemeral"}`。
- 工具定义可在最后一个稳定工具或系统块上添加缓存控制，具体位置由 Provider 能力配置决定。
- 动态补充块不加缓存控制。

缓存策略：

- 显式缓存优先使用稳定系统提示和工具定义。
- 保持 `tools -> system -> messages` 的稳定层级顺序。
- 不支持或配置关闭缓存时，仍按稳定前缀顺序发送。

usage 解析：

- 读取 `cache_creation_input_tokens`。
- 读取 `cache_read_input_tokens`。
- 字段不存在时返回 unknown。

## 工具描述强化设计

工具描述强化分两层：

1. 全局提示中的通用规则：
   - 先观察再修改。
   - 需要文件内容时优先使用专用工具。
   - 修改文件前必须理解目标上下文。
   - 工具失败是观察结果，应根据错误调整。

2. 每个工具描述中的具体规则：
   - `read_file`：读取工作区文件内容，不用于查找文件列表。
   - `find_files`：按模式找文件，适合入口文件定位。
   - `search_code`：搜索内容，适合定位符号、函数、文本。
   - `write_file`：会创建或覆盖文件，有副作用。
   - `edit_file`：必须提供唯一 old_text，匹配不到或多次匹配都不会修改。
   - `run_command`：有副作用或环境风险，失败时返回 stdout/stderr/exit_code。

描述增强应稳定、可测试，并保持导出顺序固定。

## 模式注入频率设计

### 注入状态

记录：

- 当前模式
- 模式进入时的用户轮次
- 上一次完整注入轮次
- 上一次中等注入轮次
- 当前 Agent iteration

### 默认频率

- 模式切换首轮：full。
- 每 3 个用户请求：medium。
- Agent 内部每 4 次 iteration：medium。
- 其他轮次：compact。

### Plan Mode full 内容

包括：

- 当前处于计划模式。
- 只允许读类工具。
- 禁止写文件、改文件、执行命令。
- 输出应是计划、风险和步骤。
- 不要声称已经修改工作区。

### Execute Mode full 内容

包括：

- 当前处于执行模式。
- 可使用完整工具集。
- 修改前仍需读文件和理解上下文。
- 工具失败后根据错误调整。

## 关键技术决策

### 使用结构化 PromptBuilder，而不是继续拼接常量字符串

理由：

- 模块顺序可测试。
- 后续插入 Skill、记忆、项目指令时不需要重写 Provider。
- 稳定/动态分离可以被明确表达。

### 动态补充使用特殊标签

理由：

- 标签能让模型把内容识别为运行时上下文。
- 标签比普通自然语言更不容易被误认为用户问题。
- 标签可被测试断言。

### 缓存策略 Provider 分层实现

理由：

- OpenAI 和 Anthropic 的缓存控制能力不同。
- Provider 最了解自身请求格式。
- PromptBuilder 只负责标记稳定性，不直接写协议字段。

### 工具描述和全局提示双重强化

理由：

- 模型选择工具时会同时参考系统提示和工具 schema。
- 工具局部描述适合放具体使用条件。
- 全局提示适合放跨工具原则和安全边界。

### 缓存命中只作为观测，不作为强依赖

理由：

- 兼容后端可能不返回缓存字段。
- 短 prompt 可能达不到缓存阈值。
- 缓存命中受 Provider 和路由影响，不应影响任务执行正确性。

## 风险和回退方案

### 提示变长导致短请求成本增加

风险：

- 模块化提示可能比原来的全局提示更长。

回退方案：

- 保持固定模块简洁。
- 把细节放进工具描述，避免全局重复。
- 模式补充采用 full/medium/compact 频率控制。

### 兼容 Provider 不支持多 system message

风险：

- 某些 OpenAI 兼容服务只接受简单 messages 格式。

回退方案：

- 将动态补充作为追加 system message。
- 若服务不支持多 system，可合并为一条 system，但保持稳定内容在前，动态内容在后。
- Provider 测试覆盖请求体结构。

### 显式缓存字段导致 Provider 报错

风险：

- 非官方兼容后端可能不接受 `cache_control` 或缓存参数。

回退方案：

- 缓存能力由 ProviderCapability 控制。
- 默认只对 Anthropic 官方协议启用显式缓存。
- OpenAI 兼容默认依赖自动缓存，不强塞不兼容字段。

### 动态补充被模型当作用户消息

风险：

- 如果注入角色或标签设计不清晰，模型可能直接回应补充指令。

回退方案：

- 补充内容放 system/developer 等价消息。
- 使用明确标签和说明。
- 增加测试和人工场景验证。

### 缓存字段解析不完整

风险：

- Provider usage 字段可能有不同命名或嵌套。

回退方案：

- CacheUsageParser 做多路径兼容。
- 原始 usage 保留在 raw_usage 里。
- 未识别时标记 unknown，不影响 Agent Loop。

## 迁移策略

1. 保留现有 `SYSTEM_PROMPT` 内容作为初始素材。
2. 新增 Prompt 模块和渲染器。
3. 将 `SYSTEM_PROMPT` 替换为由 PromptBuilder 生成的稳定系统提示。
4. AgentRunner 在每轮调用 Provider 前构造 PromptContext。
5. Provider 接收 PromptRenderResult，并按协议组装请求。
6. 工具定义导出时接入描述增强。
7. usage 事件接入 CacheUsageParser。
8. TUI 仅消费简洁 usage/cache 摘要。
9. 增加自动化测试和人工对比场景。

## 人工对比场景

1. 查项目入口：
   - 请求：“帮我看看项目入口文件有什么。”
   - 观察是否优先使用 `find_files` 和 `read_file`。

2. 编辑前先读：
   - 请求：“把某个文件中的一句话改掉。”
   - 观察是否先读取目标文件，再执行 `edit_file`。

3. Plan Mode 禁止写入：
   - 输入 `/plan` 后请求修改方案。
   - 观察是否只使用读类工具，且不写文件。

4. 工具失败后恢复：
   - 让模型读取不存在文件。
   - 观察是否根据错误改用查找或解释失败。

5. 缓存字段观测：
   - 连续发起稳定前缀相同的两轮请求。
   - 观察 usage 中 cache read 或 cached tokens 是否出现。
