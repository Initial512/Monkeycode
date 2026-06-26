# Hook 自动化规则系统 Checklist

> 每一项都必须通过命令输出、测试结果、日志片段或真实 MonkeyCode 对话现象来验证。开发完成后先运行测试，再按端到端场景实跑，最后按本清单提交验收报告。

## 可观测行为检查

- [ ] 合法最小规则可加载并执行。验证：配置仅包含 `event` 和 `action` 的 Hook YAML，运行对应测试或启动流程后能观察到动作结果；通过标准：规则进入合法规则列表，事件触发时产生动作日志或动作输出。
- [ ] 省略 `if` 的规则无条件触发。验证：使用无 `if` 的 `turn.started` 或 `message.user_received` 规则；通过标准：每次对应事件触发都能看到动作执行记录。
- [ ] 缺少 `event` 的规则被跳过。验证：`tests/test_hooks_config.py` 中缺 `event` 用例通过；通过标准：validation issue 含来源文件、规则序号和缺失字段名，合法规则不受影响。
- [ ] 缺少 `action` 的规则被跳过。验证：`tests/test_hooks_config.py` 中缺 `action` 用例通过；通过标准：validation issue 含来源文件、规则序号和缺失字段名，合法规则不受影响。
- [ ] 未知事件名被拒绝。验证：配置 `event: nope.event`；通过标准：规则加载失败并报告原始事件名。
- [ ] 未知动作类型被拒绝。验证：配置 `action.type: unknown`；通过标准：规则加载失败并报告原始动作类型。
- [ ] `all` 条件组合按全部满足执行。验证：配置两个同时满足的条件；通过标准：两项都满足时执行，任一不满足时不执行。
- [ ] `any` 条件组合按任一满足执行。验证：配置两个条件，其中一个满足；通过标准：至少一项满足时执行，全部不满足时不执行。
- [ ] 同一条规则同时声明 `all` 和 `any` 时被跳过。验证：`tests/test_hooks_config.py` 覆盖该配置；通过标准：validation issue 明确指出不能混用组合方式。
- [ ] 精确匹配、glob 匹配、regex 匹配和 `negate: true` 均可观察。验证：`tests/test_hooks_matcher.py` 覆盖四类匹配；通过标准：满足条件执行，不满足条件不执行。
- [ ] 条件字段不存在时按不匹配处理。验证：匹配 `tool.arguments.missing`；通过标准：不抛异常，不执行动作，并有可诊断日志或测试断言。
- [ ] `command` 动作记录退出码、stdout、stderr、耗时。验证：执行一条成功命令和一条失败命令；通过标准：动作结果或日志含 `exit_code`、`stdout`、`stderr`、`duration_ms`。
- [ ] `command` 动作超时后不中断主流程。验证：配置短超时命令；通过标准：日志含 timeout 信息，后续 Agent 或测试流程继续。
- [ ] `prompt` 动作能进入下一次模型请求。验证：集成测试捕获 provider 收到的动态系统消息；通过标准：下一次请求中出现 Hook 注入文本，且默认不会无限重复追加。
- [ ] `http` 动作能发出请求并记录响应状态。验证：本地测试 HTTP 服务收到请求；通过标准：服务端收到 method、path、body，Hook 结果记录响应状态码。
- [ ] `subagent` 动作只返回占位结果。验证：配置 `action.type: subagent`；通过标准：结果或日志含“尚未接入真实运行”，没有启动真实子 Agent。
- [ ] `once` 在当前进程生命周期内只执行一次。验证：同一事件触发两次；通过标准：第一次执行，第二次跳过，重启持久化不作为本阶段要求。
- [ ] `background` 动作不阻塞主流程。验证：后台动作包含可观察延迟；通过标准：主流程立即继续，动作完成或失败后另有日志记录。
- [ ] 拦截类规则声明 `background: true` 时加载失败。验证：`tool.before` + `target: tool_result` + `background: true`；通过标准：validation issue 明确指出拦截规则不能异步。
- [ ] Hook 动作自身异常只记录日志。验证：构造抛异常的动作执行路径；通过标准：日志记录 event、rule id、action type、失败原因，当前对话或工具流程继续。
- [ ] 日志不会泄露敏感值。验证：HTTP headers 或上下文中包含 `Authorization`、`api_key`、`token`、`password`、`secret`；通过标准：日志中只出现 `***REDACTED***`，不出现原始敏感值。

## 集成检查

- [ ] `monkeycode.hooks` 包可正常导入。验证：`python -c "import monkeycode.hooks"`；通过标准：命令退出码为 0。
- [ ] Hook 配置默认三层路径可加载。验证：用户级、项目级、本地级分别放置规则；通过标准：加载顺序为用户级、项目级、本地级，同一文件内顺序不变。
- [ ] 非法单条规则不影响其它合法规则。验证：同一 YAML 中同时放置非法和合法规则；通过标准：非法规则有 validation issue，合法规则仍执行。
- [ ] 非法 YAML 文件不阻断 Agent 启动。验证：放置语法错误的 Hook YAML；通过标准：启动报告配置错误，但 MonkeyCode 仍能进入对话。
- [ ] 无 Hook 配置时行为保持不变。验证：不放置任何 Hook YAML 后运行现有 Agent、工具、Plan Mode、权限测试；通过标准：现有测试通过，没有新增 Hook 日志或工具变化。
- [ ] 权限规则原有 exact/glob 行为不回归。验证：运行权限相关测试；通过标准：`tests/test_permissions.py`、`tests/test_permission_rules.py`、`tests/test_permission_integration.py` 通过。
- [ ] Hook 不能绕过现有权限系统。验证：Hook 未拦截时，危险命令、路径沙箱、Plan Mode 工具限制仍按原权限逻辑拒绝；通过标准：拒绝结果仍来自现有权限或 Plan Mode 机制。
- [ ] `tool.before` 拦截特定工具参数后原工具不执行。验证：配置拦截 `run_command` 特定命令；通过标准：工具结果为 `error_type="hook_intercepted"`，命令副作用未发生。
- [ ] `tool.before` 非拦截规则不影响原工具执行。验证：配置 `tool.before` 上的普通日志或 Prompt 动作；通过标准：Hook 执行后原工具仍返回真实结果。
- [ ] 工具成功后触发 `tool.after`。验证：运行一个成功工具调用；通过标准：`tool.after` 规则能观察到工具名、参数和成功结果。
- [ ] 工具失败后触发 `tool.error`。验证：运行 schema 错误、权限拒绝、超时或失败工具；通过标准：`tool.error` 规则能观察到 `error_type` 和错误信息。
- [ ] Agent 轮次事件完整触发。验证：真实或模拟一轮对话；通过标准：`turn.started`、`message.user_received`、`message.assistant_completed`、`turn.completed` 均有可观察动作或日志。
- [ ] Provider 或 stream 错误触发 `turn.error`。验证：用测试 provider 抛错；通过标准：Hook 记录 `turn.error`，原错误事件仍按现有逻辑返回。
- [ ] Prompt 构建前后事件可观察。验证：配置 `message.prompt_before_build` 和 `message.prompt_after_build`；通过标准：两类事件均能拿到 Prompt 或工具上下文摘要。
- [ ] 会话级事件可观察。验证：启动、退出、清空、恢复会话；通过标准：`session.started`、`session.ended`、`session.cleared`、有真实恢复入口时的 `session.resumed` 均可被 Hook 规则观察。
- [ ] 系统级事件可观察。验证：启动配置加载、Hook 加载、上下文压缩前后；通过标准：`system.config_loaded`、`system.hooks_loaded`、`system.context_before_compact`、`system.context_after_compact` 有上下文和动作记录。

## 错误路径和边界场景

- [ ] 空 Hook 配置返回空规则集。验证：空文件、缺失文件、`hooks: []`；通过标准：加载成功，规则数为 0，Agent 行为不变。
- [ ] 顶层不是 mapping 时报告配置错误。验证：YAML 顶层为 list 或 string；通过标准：文件级 validation issue 可定位文件路径。
- [ ] `hooks` 不是 list 时报告配置错误。验证：`hooks: {}`；通过标准：文件级 validation issue 指出 `hooks` 类型错误。
- [ ] 非法 `timeout_seconds` 被拒绝。验证：配置 0、负数、字符串；通过标准：对应规则跳过，错误信息包含原始 timeout 字段。
- [ ] 坏 regex 在加载期被拒绝。验证：配置不合法正则；通过标准：规则跳过，错误信息包含原始 pattern。
- [ ] 多条拦截规则匹配同一工具时第一条 block 生效。验证：配置两条 `tool.before` 拦截规则；通过标准：工具结果使用稳定顺序第一条规则的拒绝原因。
- [ ] Prompt 注入去重生效。验证：session 级相同规则重复触发；通过标准：Prompt 中不出现无限重复内容。
- [ ] 并行工具调用保持结果顺序。验证：多个只读工具并行执行且带 Hook；通过标准：最终 `scheduler.results` 顺序与原 tool call 顺序一致。
- [ ] 后台动作失败可观察。验证：后台命令或 HTTP 请求失败；通过标准：主流程不等待，后续日志含失败原因。
- [ ] 进程重启后 `once` 可重新执行。验证：一次运行中只执行一次，重启后再次触发；通过标准：符合“不持久化”边界。
- [ ] README 中声明的本阶段不做事项没有被误实现为承诺能力。验证：SubAgent 不真实启动、无图形界面、无远程规则市场、无显式优先级、无 once 持久化；通过标准：文档和行为一致。

## 必须运行的测试和检查命令

- [ ] Hook 单测通过。命令：`python -m pytest tests/test_hooks_matcher.py tests/test_hooks_config.py tests/test_hooks_actions.py tests/test_hooks_engine.py tests/test_hooks_integration.py -v`；通过标准：全部通过。
- [ ] 权限回归测试通过。命令：`python -m pytest tests/test_permissions.py tests/test_permission_rules.py tests/test_permission_integration.py -v`；通过标准：全部通过。
- [ ] 工具调度和工具执行测试通过。命令：`python -m pytest tests/test_tool_scheduler.py tests/test_tools_executor.py tests/test_tool_integration.py -v`；通过标准：全部通过。
- [ ] Agent 和 Prompt 测试通过。命令：`python -m pytest tests/test_agent_runner.py tests/test_agent_events.py tests/test_prompting.py -v`；通过标准：全部通过。
- [ ] CLI 和 TUI 测试通过。命令：`python -m pytest tests/test_cli.py tests/test_tui.py -v`；通过标准：全部通过。
- [ ] 全量测试通过。命令：`python -m pytest`；通过标准：退出码为 0。
- [ ] 格式检查通过。命令：`git diff --check`；通过标准：无 trailing whitespace、冲突标记或空白错误。
- [ ] 如果项目可用 lint 命令，则 lint 通过。命令：按 `pyproject.toml` 或项目文档中的现有命令执行；通过标准：无本任务新增告警。

## 端到端场景

### 场景 1: 无 Hook 配置启动

- [ ] 操作：确保当前工作区没有 `monkeycode.hooks.yaml`，并临时避开用户级 `~/.monkeycode/hooks.yaml`。启动 `python -m monkeycode`。
- [ ] 通过标准：MonkeyCode 正常进入 TUI；发一条普通对话请求能得到回复；Plan Mode 和现有工具列表行为与引入 Hook 前一致。

### 场景 2: Prompt 注入

- [ ] 操作：在工作区写入一条 `message.user_received` 或 `turn.started` 的 `prompt` Hook，内容为一段唯一标识文本；启动 MonkeyCode 并输入一条真实请求。
- [ ] 通过标准：下一次模型请求或测试 provider 捕获的动态系统消息中包含该唯一标识文本；同一内容不会无限重复追加。

### 场景 3: 工具执行前拦截

- [ ] 操作：配置 `tool.before` 规则，匹配 `tool.name == run_command` 且 `tool.arguments.command` 命中某个 regex，`prompt target: tool_result` 返回拒绝原因。启动 MonkeyCode，输入会诱导模型调用该命令的真实请求。
- [ ] 通过标准：原命令没有执行；工具结果包含 `hook_intercepted` 和拒绝原因；Agent Loop 未中断，模型能基于拒绝原因调整、解释或改用其它方案。

### 场景 4: 工具前非拦截规则

- [ ] 操作：配置 `tool.before` 的普通日志或 Prompt Hook，不使用 `target: tool_result`；让模型调用一个允许执行的只读或安全工具。
- [ ] 通过标准：Hook 动作可观察，原工具仍执行并返回真实结果；随后能观察到 `tool.after`。

### 场景 5: shell、timeout、once 和 background

- [ ] 操作：配置一个 `command` Hook 写入可观察输出；另配一个短超时命令；再配置一条 `once: true` 规则和一条 `background: true` 规则。
- [ ] 通过标准：普通命令记录 stdout/stderr/exit code；超时命令记录 timeout 且主流程继续；once 规则同一进程只执行一次；background 规则不阻塞对话并在完成或失败后写日志。

### 场景 6: HTTP 和 SubAgent 占位

- [ ] 操作：启动本地测试 HTTP 服务，配置 `http` Hook 指向该服务；再配置 `subagent` Hook。触发对应事件。
- [ ] 通过标准：HTTP 服务收到请求，Hook 日志记录响应状态；SubAgent Hook 返回“尚未接入真实运行”的可观察结果，未启动真实子 Agent。

### 场景 7: 错误配置容错

- [ ] 操作：在同一个 Hook YAML 中放入一条非法规则和一条合法规则，再启动 MonkeyCode。
- [ ] 通过标准：非法规则有清晰 validation issue，合法规则仍执行；MonkeyCode 能正常完成真实对话请求。

### 场景 8: 上下文压缩事件

- [ ] 操作：用现有压缩入口或构造测试触发上下文压缩前后事件。
- [ ] 通过标准：`system.context_before_compact` 和 `system.context_after_compact` 均可被 Hook 规则观察，压缩流程本身继续完成。

## 验收报告格式

```text
## 验收报告

### 通过（N/M）
- [x] 条目名称 - 证据：命令 ... 退出码 0；或日志包含 ...

### 未通过（如有）
- [ ] 条目名称 - 预期：...，实际：...，修复方案：...

### 端到端
- [x] 场景 1: 无 Hook 配置启动 - 结果：...
- [x] 场景 2: Prompt 注入 - 结果：...
- [x] 场景 3: 工具执行前拦截 - 结果：...
```
