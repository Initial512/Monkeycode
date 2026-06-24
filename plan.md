# MonkeyCode 纯对话 TUI 阶段技术设计

## 架构概览

本阶段采用分层 CLI 架构：

1. 入口层负责解析启动参数、加载配置并启动交互循环。
2. TUI 交互层负责读取用户输入、打印模型流式输出、处理退出命令和展示可读错误。
3. 会话层负责维护当前进程内的多轮消息历史。
4. Provider 抽象层定义统一的流式对话接口。
5. Provider 实现层分别适配 Anthropic Claude Messages API 和 OpenAI 兼容 Chat Completions API。
6. SSE 解析层负责从 HTTP 流中解析 Server-Sent Events，并把协议事件转换成统一的文本增量。

交互层只依赖统一 Provider 接口，不直接拼接 Anthropic Claude 或 OpenAI 的请求体、请求头、事件字段。

## 组件和模块划分

### CLI 入口

职责：

- 提供 `monkeycode` 命令入口。
- 接收可选配置文件路径参数。
- 调用配置加载器并创建对应 Provider。
- 启动交互式会话。

不承担：

- 不直接处理具体 API 协议。
- 不保存长期会话历史。

### 配置模块

职责：

- 从 YAML 文件读取配置。
- 校验必填字段：`protocol`、`model`、`base_url`、`api_key`。
- 校验 `protocol` 只接受 `anthropic` 或 `openai`。
- 读取可选的生成参数和 Claude thinking 参数。
- 对外返回结构化配置对象。

建议配置结构：

```yaml
protocol: anthropic
model: claude-sonnet-4-6
base_url: https://api.anthropic.com
api_key: sk-ant-...

options:
  max_tokens: 2048
  temperature: 0.7
  thinking:
    type: adaptive
    effort: medium
```

四个核心字段仍是必填字段；`options` 是非必填扩展字段，用于满足 `extended thinking` 和后续生成参数需求。若用户不配置 `options`，程序使用安全默认值。

### 会话模块

职责：

- 保存当前进程内的消息历史。
- 每轮用户输入后追加 `user` 消息。
- Provider 流式输出完成后追加完整 `assistant` 回复。
- 在 Provider 报错时不把失败的 assistant 回复写入历史。

会话历史只在当前进程内存在，程序退出后丢弃。

### Provider 抽象层

职责：

- 定义统一的流式对话接口。
- 屏蔽不同后端的 endpoint、headers、request body 和 SSE 事件差异。
- 统一抛出配置错误、认证错误、网络错误、协议错误和服务端错误。

核心接口：

- `stream_chat(messages, config) -> Iterable[StreamEvent]`

`messages` 使用统一消息格式；返回值持续产生增量事件。TUI 只消费统一事件，不关心底层协议。

### Anthropic Provider

职责：

- 使用 Anthropic Messages API。
- 将统一消息格式转换为 Anthropic `messages` 格式。
- 根据配置生成 Anthropic 请求头和请求体。
- 支持流式响应。
- 根据可选 `options.thinking` 传递 Claude thinking 配置。
- 只把可展示的文本内容作为普通回复输出。

thinking 处理策略：

- 若 `options.thinking.type` 存在，则透传为 Claude 请求中的 `thinking` 配置。
- 对支持 `type: adaptive` 的模型优先使用 `adaptive`。
- 对仍需预算的模型，可支持 `type: enabled` 和 `budget_tokens`。
- 流式解析时，普通回答文本进入终端输出和 assistant 历史。
- thinking 或 redacted thinking 相关块默认不作为普通回答打印；若后续需要展示摘要，必须作为单独策略扩展，不在本阶段默认开启。

### OpenAI Provider

职责：

- 使用 OpenAI 兼容 Chat Completions API。
- 请求体设置 `stream: true`。
- 将统一消息格式转换为 OpenAI `messages` 格式。
- 从流式 chunk 的 `choices[].delta.content` 中提取增量文本。
- 处理 `[DONE]` 终止事件。

选择 Chat Completions API 的原因：

- 用户要求 `base_url` 可切换官方或兼容服务地址。
- 现实中的 OpenAI 兼容服务普遍实现 `/chat/completions`。
- OpenAI 当前更推荐 Responses API 做新流式应用，但 Responses API 在第三方兼容服务中的覆盖通常弱于 Chat Completions。本阶段优先满足兼容后端切换。

### SSE 解析层

职责：

- 读取 HTTP 响应字节流。
- 按 SSE 事件边界解析 `event:` 和 `data:` 行。
- 忽略空心跳事件。
- 将 JSON `data` 交给对应 Provider 解析。
- 在 OpenAI `[DONE]` 或 Anthropic 完成事件出现时结束流。

SSE 解析层只负责事件帧，不理解具体模型字段。具体字段解释由 Provider 实现负责。

### TUI 交互层

职责：

- 打印启动信息和当前 Provider/模型摘要，但不打印 `api_key`。
- 提供输入提示，例如 `You > `。
- 对模型输出逐字或小片段刷新到终端。
- 每轮回复结束后打印换行并回到输入提示。
- 支持退出命令：`/exit`、`/quit`、`exit`、`quit`。
- 捕获可预期异常并展示简洁错误。

本阶段不引入复杂全屏 TUI 框架。普通 stdin/stdout 循环更符合最小可用目标，也便于在 `tmux` 中做端到端测试。

## 核心数据结构

### AppConfig

字段：

- `protocol: Literal["anthropic", "openai"]`
- `model: str`
- `base_url: str`
- `api_key: SecretStr 或等价封装`
- `options: dict`

职责：

- 表示完整运行配置。
- 对敏感字段提供脱敏显示。

### ChatMessage

字段：

- `role: Literal["user", "assistant"]`
- `content: str`

职责：

- 表示 Provider 抽象层的统一消息格式。
- 本阶段不引入 tool、function、file、image 等内容类型。

### StreamEvent

字段：

- `type: Literal["text_delta", "done"]`
- `text: str | None`

职责：

- 表示 Provider 交给 TUI 的统一流式事件。
- 本阶段只需要文本增量和完成事件。

### ProviderError

分类：

- `ConfigError`
- `UnsupportedProtocolError`
- `AuthenticationError`
- `NetworkError`
- `ApiStatusError`
- `StreamParseError`

职责：

- 为 TUI 提供可读错误分类。
- 防止底层 HTTP、JSON 或 SDK 异常直接穿透到用户终端。

## 模块交互和数据流

### 启动流程

1. 用户运行 `monkeycode`。
2. CLI 入口确定配置文件路径。
3. 配置模块读取 YAML 并校验必填字段。
4. Provider 工厂根据 `protocol` 创建对应 Provider。
5. TUI 打印启动摘要并进入输入循环。

### 单轮对话流程

1. TUI 读取用户输入。
2. 若输入是退出命令，结束程序。
3. 会话模块追加用户消息。
4. TUI 调用 Provider 的统一流式接口。
5. Provider 发送 HTTP 流式请求。
6. SSE 解析层持续产出事件帧。
7. Provider 将协议事件转换成 `text_delta`。
8. TUI 立即打印每个文本增量并刷新输出。
9. TUI 收集本轮完整 assistant 文本。
10. 流结束后，会话模块追加 assistant 消息。
11. TUI 回到下一轮输入提示。

### 错误流程

1. 配置错误发生在启动阶段，程序打印明确错误并退出。
2. API 调用错误发生在单轮对话阶段，TUI 打印错误摘要。
3. 认证、网络、服务端状态码、流解析异常被映射为统一错误。
4. 出错轮次不追加 assistant 历史。
5. 若交互循环仍可继续，TUI 回到输入提示；若配置无法继续，程序退出。

## 关键技术决策和理由

### 使用 `httpx` 直接处理 HTTP 和 SSE

理由：

- 两个 Provider 都需要通过 `base_url` 切换官方或兼容服务。
- 直接处理 HTTP 流可以统一 Anthropic 和 OpenAI 的 SSE 解析。
- 避免 SDK 隐藏协议细节，便于测试错误路径和流式边界。

风险：

- 需要自己处理 SSE 帧和协议字段。

回退方案：

- 如果直接 HTTP 处理复杂度过高，可只在 Provider 内部局部使用官方 SDK，但 Provider 接口不变化。

### OpenAI 使用 Chat Completions 而不是 Responses API

理由：

- 本阶段强调 OpenAI 兼容后端和 `base_url` 可替换。
- Chat Completions 是第三方兼容服务最常见的流式协议。
- Responses API 可作为后续 OpenAI Provider 的新实现或新增 `protocol` 变体。

风险：

- 官方新能力可能优先进入 Responses API。

回退方案：

- 后续增加 `openai_responses` Provider，不影响现有 TUI 和会话层。

### Claude thinking 作为可选配置处理

理由：

- `extended thinking` 在不同 Claude 模型上的推荐参数会变化。
- 用户要求 YAML 有四个核心字段，但 spec 也要求支持启用 thinking。
- 把 thinking 放入可选 `options.thinking` 可以兼顾最小配置和扩展能力。

风险：

- 不同模型对 `thinking` 参数支持不完全一致，错误可能来自服务端。

回退方案：

- 当服务端返回 thinking 参数不支持时，展示清晰错误，提示用户调整 `options.thinking` 或模型。

### 当前进程内保存多轮历史

理由：

- spec 明确本阶段需要多轮上下文，但不要求持久化。
- 内存列表最简单，行为可观察，方便测试。

风险：

- 长对话可能超过模型上下文窗口。

回退方案：

- 本阶段先给出服务端错误；后续再加入截断、摘要或持久化记忆。

### 普通命令行循环优先于复杂 TUI 框架

理由：

- spec 不要求复杂全屏组件。
- 标准 stdin/stdout 更容易在 Windows PowerShell 和 `tmux` 中验证。
- 对流式逐字打印更直接。

风险：

- 交互体验不如完整 TUI 框架。

回退方案：

- 后续可在不改变 Provider 和会话层的情况下替换交互层。

## 测试和验证设计

### 自动化测试重点

1. 配置读取和必填字段校验。
2. 不支持 `protocol` 的错误信息。
3. Provider 工厂是否创建正确后端。
4. SSE 解析器是否能解析多行事件、空事件和终止事件。
5. OpenAI Provider 是否从 `choices[].delta.content` 提取文本。
6. Anthropic Provider 是否只输出普通文本增量。
7. 会话模块是否在成功流式回复后保存 assistant 历史。
8. API 报错时是否不追加失败 assistant 历史。
9. 错误展示是否脱敏 `api_key`。

### 端到端测试重点

开发完成后必须使用 `tmux` 执行：

1. 在 `tmux` 中启动 MonkeyCode。
2. 使用 OpenAI 配置输入真实问题，观察流式输出。
3. 连续输入第二轮问题，验证上下文引用。
4. 使用 Anthropic Claude 配置输入真实问题，观察流式输出。
5. 启用 Claude thinking 配置完成一次流式对话。
6. 修改配置为不支持的 `protocol`，验证错误信息。
7. 删除或替换 `api_key`，验证认证错误和脱敏表现。
8. 对照 `checklist.md` 逐项记录结果。

## 风险和回退方案

1. Windows 环境中 `tmux` 不可用。
   - 回退方案：先检查是否安装 `tmux`。若不可用，记录阻塞并使用可用终端手段补充验证，但最终报告必须明确说明未满足 AGENTS.md 的 `tmux` 要求。

2. Anthropic 模型 thinking 参数随模型版本变化。
   - 回退方案：保持配置透传和错误清晰，不在代码中强行假设所有 Claude 模型都支持同一种 thinking 参数。

3. OpenAI 兼容服务的流式 chunk 格式不完全一致。
   - 回退方案：以官方 Chat Completions 流式格式为主，解析缺失字段时跳过空 chunk，并在无法解析时给出协议错误。

4. 真实 API key 在测试环境不可用。
   - 回退方案：自动化测试使用 mock HTTP 流覆盖协议行为；真实端到端测试需要用户提供有效配置，否则验收报告中标记真实 API 测试阻塞。

5. 长会话上下文超限。
   - 回退方案：本阶段不实现摘要或截断，只展示服务端错误；后续阶段再扩展会话压缩。
