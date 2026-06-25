# MonkeyCode 上下文管理技术设计

## 架构概览

新增一个上下文管理层，放在 Agent Loop 发起 provider 请求之前。它负责两件事：

1. 轻量预防：检查工具结果消息大小，把过大的工具结果归档到 workspace 内文件，并把历史里的工具结果替换为预览。
2. 重量兜底：当估算上下文接近窗口上限时，复用当前 provider 生成结构化摘要，替换较早历史，保留近期原文。

上下文管理层不改变 provider 协议、不改变工具权限系统、不改变工具执行流程；它只改写传给 provider 的会话历史，并把归档文件路径写回历史，供后续 `read_file` 重新读取。

## 组件和模块划分

- `ContextConfig`：保存上下文窗口、阈值、安全余量、近期保留策略和归档目录配置。
- `TokenEstimator`：记录最近一次 API usage，基于 usage 锚点和字符数估算当前历史 token。
- `ToolResultArchiver`：将完整工具结果写入 `<workspace>/.monkeycode/context/archives/`，生成预览消息。
- `ConversationCompactor`：判断是否需要重量兜底摘要，调用 provider 生成正式摘要并替换较早消息。
- `ContextManager`：对外提供“请求前压缩”和“手动压缩”两个入口，协调估算、归档、摘要和熔断。
- TUI 命令入口：新增 `/compact`，触发手动重量兜底压缩；自动压缩仍发生在每次 API 请求前。

## 核心接口和数据结构

配置新增顶层 `context` 段，未配置时使用默认值：

```yaml
context:
  enabled: true
  context_window_tokens: 32000
  auto_safety_margin_tokens: 13000
  manual_safety_margin_tokens: 3000
  recent_tail_tokens: 10000
  recent_tail_min_messages: 5
  single_tool_result_tokens: 6000
  turn_tool_results_tokens: 12000
  archive_dir: ".monkeycode/context"
```

关键行为接口：

- `ContextManager.prepare_before_request(session, mode, prompt_payload, tools)`：每次 provider 请求前调用；先轻量归档，再按自动余量判断是否摘要。
- `ContextManager.compact_now(session)`：由 `/compact` 调用；使用手动余量判断并尽量执行重量兜底。
- `ContextManager.record_usage(usage)`：由 `AgentRunner` 在收到 provider usage 事件后调用，更新估算锚点。
- `ContextManager.format_status()`：返回简短状态，用于 TUI 展示归档数量、摘要状态或熔断状态。

归档后的工具结果消息仍保持 `role="tool"` 和原 `tool_call_id`，内容变为 JSON 字符串，包含：

- 原工具名、成功状态和错误字段摘要。
- `archived: true`。
- `archive_path`：workspace 相对路径。
- `preview`：按字符截断的可读预览。
- `instruction`：需要完整细节时使用 `read_file` 读取归档路径。

重量摘要替换为普通历史消息，不伪造工具调用。摘要后追加一条边界消息，说明摘要和预览不是完整事实来源，需要细节必须重新读取归档或源文件。

## 模块交互和数据流

1. 用户输入进入 `ChatSession`。
2. `AgentRunner` 构造 prompt payload 和工具定义。
3. 发起 provider 请求前调用 `ContextManager.prepare_before_request()`。
4. 轻量预防扫描历史中的工具结果：
   - 单个结果超阈值立即归档。
   - 同一批工具结果合计超阈值时，从大到小归档。
5. `TokenEstimator` 估算系统提示、工具定义和会话历史总量。
6. 如果估算值超过 `context_window_tokens - safety_margin`，`ConversationCompactor` 发起摘要请求：
   - 不传 tools。
   - `allow_tool_calls=False`。
   - prompt 明确禁止工具调用，要求先内部分析草稿，再只输出正式摘要。
7. 摘要成功后，保留尾部约 10000 token 或至少 5 条消息，较早消息替换为结构化摘要和边界消息。
8. provider 正常流式返回；`usage` 事件更新估算锚点。
9. 工具执行结束后，工具结果先按现有流程进入 session；下一次 provider 请求前再统一压缩。

## 关键技术决策

- 归档目录放在 workspace 内：复用现有 `read_file`，不新增跨目录读取能力。
- 默认窗口使用 `32000`：对未知模型偏保守，避免上下文溢出；大窗口模型可通过配置覆盖。
- 归档文件使用 JSON：完整保留 `ToolResult.to_dict()`，便于人读和后续工具读取。
- 摘要请求复用当前 provider：保持 OpenAI/Anthropic 一致，不新增 provider 类型。
- 摘要不携带工具定义：同时设置 `allow_tool_calls=False`，满足“禁止工具调用”。
- 手动命令使用 `/compact`：和现有 `/plan`、`/default`、`/cancel` 风格一致。
- 熔断计数保存在会话级上下文管理器内：连续失败 3 次后本会话停止重量摘要，但轻量归档继续工作。

## 风险和回退方案

- 估算不准：通过安全余量、保守默认窗口和 usage 锚点降低风险。
- 摘要模型输出格式不稳定：解析失败算作摘要失败，不替换原历史。
- provider 不支持工具禁用字段：不传 tools 仍能避免真实工具调用。
- 历史压缩破坏工具关联：轻量归档保持 `tool_call_id`；重量摘要只压缩较早完整片段，尾部保留近期工具链。
- 归档文件造成项目目录变脏：默认写入 `.monkeycode/context/`，后续可由用户或项目 `.gitignore` 管理；本功能不主动删除归档。
