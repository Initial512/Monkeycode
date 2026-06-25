# MonkeyCode 五层权限系统技术设计

## 架构概览

权限系统作为工具执行前的统一网关接入 MonkeyCode。整体调用链保持现有 Agent Loop 不变：

1. 模型在流式响应中请求工具调用。
2. `ToolScheduler` 负责按读写安全性分批调度工具。
3. `ToolExecutor` 完成工具查找、JSON 参数解析和 schema 校验。
4. 权限系统在真实工具执行前做统一决策。
5. 决策为允许时执行工具；决策为拒绝时返回结构化 `ToolResult`。
6. Agent Loop 将工具结果写回对话历史，模型继续下一轮判断。

五层防御按固定顺序判断：

1. 危险命令黑名单：只针对命令工具，命中后硬拒绝，不受配置、模式和人工确认影响。
2. 路径沙箱：对可识别路径先解析真实路径，再限制在 workspace 内，越界硬拒绝。
3. 会话临时规则：由人在回路选择“本会话允许”产生，只存在内存中，优先级最高。
4. YAML 分层规则：本地级 > 项目级 > 用户级，命中后直接 allow 或 deny。
5. 权限模式与人在回路：规则未命中时，根据 strict/default/allow 得出 allow、deny 或 ask；ask 交给用户确认。

Plan Mode 保持独立边界：`ToolScheduler` 仍先拒绝计划模式下的副作用工具。权限系统不能放松 Plan Mode，只能在被 Plan Mode 允许的工具上继续判断权限。

## 组件划分

### PermissionManager

职责：

- 接收工具名、已解析参数、工具策略和当前 workspace。
- 按五层顺序输出最终权限决策。
- 将拒绝转换为结构化权限错误结果。
- 调用人在回路确认器，并根据用户选择更新本次、本会话或本地永久规则。

接入点：

- `ToolExecutor.execute()` 在 schema 校验通过后、工具真实执行前调用。
- `ToolExecutor` 构造时接收可选 `PermissionManager`；未传时使用默认权限管理器。

### PermissionRuleStore

职责：

- 加载用户级、项目级、本地级 YAML 权限规则。
- 校验规则格式和结果值。
- 按优先级返回首个匹配规则。
- 支持写入本地级永久规则。

配置路径：

- 用户级：`~/.monkeycode/permissions.yaml`
- 项目级：`<workspace>/monkeycode.permissions.yaml`
- 本地级：`<workspace>/.monkeycode/permissions.local.yaml`

规则格式：

```yaml
rules:
  run_command(git *): allow
  run_command(rm *): deny
  write_file(*.env): deny
```

### PermissionRuleMatcher

职责：

- 解析 `tool(pattern)` 规则键。
- 对工具名做精确匹配。
- 对目标值做精确或 glob 匹配。
- 将不同工具参数归一化为可匹配目标值。

目标值规则：

- `run_command` 使用 `command` 参数。
- 文件类工具使用 `path` 参数。
- 搜索类工具优先使用 `path`、`pattern` 或 `query` 中最能表达目标范围的字段。
- 无可识别目标值时使用空字符串，仍允许 `tool(*)` 规则匹配。

### DangerousCommandGuard

职责：

- 维护不可配置绕过的危险命令正则列表。
- 在 `run_command` 执行前判断 `command` 文本。
- 命中时返回 `deny`，并标注 `permission_layer=blacklist`。

黑名单覆盖类别：

- 递归删除根目录或系统路径。
- Windows / PowerShell 强制删除系统目录或用户主目录。
- 格式化磁盘、删除卷、清空分区等磁盘破坏命令。
- 关停或破坏关键系统路径的明显高危命令形态。

### PathSandbox

职责：

- 统一识别工具参数中的路径字段。
- 使用现有 `WorkspaceGuard` 解析真实路径并判断 workspace 前缀。
- 对越界路径返回硬拒绝。

设计决策：

- 文件工具内部已有 `WorkspaceGuard`，权限层仍要做前置路径检查，用来保证“执行前拒绝”的一致行为和统一 metadata。
- 对不存在但即将写入的路径，解析父路径并判断父路径位于 workspace 内。
- 搜索工具遍历 workspace 时不允许扩大 root；如果未来加入可选 root 参数，也必须经过沙箱。

### PermissionModePolicy

职责：

- 在规则未命中时，根据权限模式给出 allow、deny 或 ask。

模式语义：

- `strict`：读类工具可允许；写类和命令类工具在无明确 allow 时进入 ask，非交互时 deny。
- `default`：读类工具允许；写类和命令类工具 ask。
- `allow`：除黑名单和路径沙箱外允许；仍保留 Plan Mode 拒绝。

工具类别来自现有 `ToolPolicy.category`：

- `read`：读类工具。
- `write`：写入或编辑文件。
- `command`：命令执行。
- 其他类别默认按有副作用处理。

### PermissionPrompter

职责：

- 在 TUI 中展示人工确认提示。
- 接收用户选择：本次允许、本会话允许、永久允许、拒绝。
- 非交互输入或 EOF 时返回拒绝。

提示内容：

- 工具名。
- 关键参数摘要。
- 当前权限模式。
- 未命中规则说明或风险说明。
- 可选输入：`y` 本次允许、`s` 本会话允许、`p` 永久允许、`n` 拒绝。

集成方式：

- `run_chat_loop()` 创建 TUI prompter 并传给默认工具执行器。
- 测试和非交互场景可使用默认拒绝 prompter 或脚本化 prompter。

## 核心接口

### PermissionMode

枚举值：

- `strict`
- `default`
- `allow`

CLI 参数：

```text
--permission-mode strict|default|allow
```

未传时使用 `default`。

### PermissionDecision

字段：

- `action`: `allow`、`deny`、`ask`
- `reason`: 用户和模型可理解的原因
- `layer`: `blacklist`、`sandbox`、`session`、`local`、`project`、`user`、`mode`、`human`
- `rule`: 命中的规则字符串，可为空
- `mode`: 当前权限模式
- `metadata`: 扩展信息，例如匹配目标、风险类别、路径解析结果

### PermissionRequest

字段：

- `tool_name`
- `arguments`
- `tool_policy`
- `workspace_root`
- `mode`
- `match_target`
- `risk_summary`

### PermissionPrompter

接口语义：

```text
confirm(request, decision_context) -> human decision
```

返回结果：

- `allow_once`
- `allow_session`
- `allow_permanent`
- `deny`

### ToolResult 权限元数据

权限拒绝时返回：

- `success=False`
- `error_type="permission_denied"` 或更具体的 `dangerous_command_denied`、`path_outside_workspace`
- `error_message` 为用户和模型可读的拒绝原因
- `metadata.permission_decision`
- `metadata.permission_layer`
- `metadata.permission_rule`
- `metadata.permission_mode`
- `metadata.permission_target`

## 数据结构

### PermissionRule

字段：

- `raw_key`
- `tool_name`
- `pattern`
- `effect`: `allow` 或 `deny`
- `layer`: `user`、`project`、`local`、`session`
- `source_path`

### PermissionConfig

字段：

- `rules`: 权限规则列表
- `source_path`: 配置来源路径
- `layer`: 配置层级

### SessionPermissionRules

字段：

- 当前进程内的 `PermissionRule` 列表
- 仅由“本会话允许”写入
- 不落盘

### DangerousCommandPattern

字段：

- `name`
- `pattern`
- `message`

## 模块交互和数据流

### 工具执行路径

1. `ToolScheduler` 收到工具调用。
2. Plan Mode 先拒绝计划模式下的副作用工具。
3. `ToolExecutor` 查找工具、解析参数、执行 schema 校验。
4. `PermissionManager` 构造权限请求。
5. `DangerousCommandGuard` 检查命令黑名单。
6. `PathSandbox` 检查可识别路径。
7. `PermissionRuleStore` 依次检查会话、本地、项目、用户规则。
8. `PermissionModePolicy` 处理未命中情况。
9. 如需人工确认，`PermissionPrompter` 获取用户选择。
10. allow 时执行工具；deny 时返回结构化工具结果。
11. Agent Loop 将结果写回模型上下文。

### 人在回路路径

1. 权限决策为 ask。
2. TUI 显示确认提示并读取输入。
3. 用户选择本次允许：当前调用继续，不新增规则。
4. 用户选择本会话允许：新增会话规则，当前调用继续。
5. 用户选择永久允许：写入本地级 YAML，当前调用继续。
6. 用户拒绝或输入结束：返回权限拒绝工具结果。

### 配置加载路径

1. CLI 创建工具执行器时传入 workspace。
2. 权限规则加载器读取用户级、项目级、本地级配置。
3. 缺失文件视为无规则。
4. YAML 格式错误、规则键错误、结果值非法时抛配置错误。
5. 永久允许时确保 `.monkeycode` 目录存在，并更新本地级 YAML。

## 关键技术决策及理由

### 权限网关放在 ToolExecutor，而不是每个工具内部

理由：

- 可以保证所有工具统一经过权限检查。
- 避免每个工具重复实现规则、模式和人工确认逻辑。
- 仍保留工具内部校验作为第二道防线。

### Plan Mode 仍由 ToolScheduler 先处理

理由：

- Plan Mode 是任务模式限制，不是用户授权问题。
- 即使用户选择 `allow` 权限模式，也不能让计划模式写文件或执行命令。
- 保持上一章 Agent Loop 的调度模型稳定。

### 黑名单和路径沙箱不允许配置覆盖

理由：

- 这两层属于安全硬边界。
- 用户配置和人工确认只能降低普通操作打断，不能绕过明显破坏性风险。

### 永久允许默认写入本地级配置

理由：

- 只影响当前项目本机环境。
- 不默认污染用户全局配置。
- 不鼓励把个人信任选择提交给团队。

### 规则匹配使用工具名和单一目标值

理由：

- 用户给定格式是 `工具名(模式)`，简单可读。
- 对当前六个核心工具足够表达常见需求。
- 复杂多字段策略留给未来权限系统增强，不在本阶段扩展。

### 非交互场景默认拒绝 ask

理由：

- 无法获得明确授权时不能默认执行敏感操作。
- 便于测试和脚本运行形成稳定结果。

## 错误处理

1. 黑名单拒绝：
   - `error_type="dangerous_command_denied"`
   - metadata 标注 `permission_layer="blacklist"`
2. 路径越界：
   - `error_type="path_outside_workspace"`
   - metadata 标注 `permission_layer="sandbox"`
3. 规则拒绝：
   - `error_type="permission_denied"`
   - metadata 标注命中层级和规则。
4. 人工拒绝：
   - `error_type="permission_denied"`
   - metadata 标注 `permission_layer="human"`。
5. 配置错误：
   - 启动或加载时返回清晰配置错误，提示具体文件和规则。

所有工具权限拒绝都必须返回工具结果，不抛出未捕获异常；只有配置加载错误属于启动阶段配置错误。

## 测试设计

### 单元测试

- 危险命令黑名单：
  - `rm -rf /`
  - PowerShell 递归强制删除系统路径
  - 格式化磁盘类命令
  - 在 `allow` 模式和 allow 规则下仍拒绝
- 路径沙箱：
  - `../secret.txt`
  - 绝对路径指向 workspace 外
  - symlink 指向 workspace 外
  - 写入不存在文件时父目录越界
- 规则引擎：
  - 精确匹配
  - glob 匹配
  - 本地覆盖项目，项目覆盖用户
  - 会话规则最高优先级
  - 非法规则格式报错
- 权限模式：
  - strict 下敏感工具 ask 或 deny
  - default 下读工具 allow，写和命令 ask
  - allow 下普通写和命令 allow
- 人在回路：
  - 本次允许不产生规则
  - 本会话允许产生内存规则
  - 永久允许写入本地 YAML
  - EOF 默认拒绝

### 集成测试

- `run_command(git status)` 在规则 allow 时执行。
- `write_file(.env)` 被 deny 规则拒绝，文件不被创建。
- 权限拒绝结果进入会话历史，模型第二轮可以改用其他工具。
- Plan Mode 下 `run_command` 仍被计划模式拒绝，不被权限 allow 绕过。
- TUI 权限提示不泄露 API key。

### 端到端测试

按 `AGENTS.md` 优先使用 tmux：

1. 启动 MonkeyCode。
2. 请求执行危险命令，观察黑名单拒绝。
3. 请求执行允许的 `git status`，观察规则放行。
4. 请求写入文件，观察人工确认。
5. 请求越界路径，观察沙箱拒绝。
6. 检查 Agent Loop 是否继续输出最终回复。

如果当前 Windows 环境没有 tmux，记录 `tmux` 缺失，并使用 PowerShell stdin/stdout 脚本替代上述流程。

## 风险和回退方案

### 黑名单误拦截正常命令

风险：

- 正则过宽可能拦截用户本来想运行的安全命令。

回退：

- 黑名单只覆盖明显高危模式。
- 返回错误信息说明命中的风险类别。
- 用户可换用更具体、更安全的命令，但不能配置绕过黑名单。

### 人工确认阻塞自动化测试

风险：

- TUI 确认会阻塞非交互测试。

回退：

- 非交互 prompter 默认拒绝。
- 测试使用脚本化 prompter 注入选择。

### 永久规则写入影响仓库状态

风险：

- `.monkeycode/permissions.local.yaml` 可能出现在工作区。

回退：

- 将本地权限文件加入 `.gitignore`。
- 测试在临时目录验证写入。

### 规则格式过于简单

风险：

- 单一 `tool(pattern)` 无法表达复杂条件。

回退：

- 本阶段只支持计划中的简单格式。
- 后续如需复杂策略，可扩展为结构化规则，但不影响当前格式。

### Windows shell 命令形态复杂

风险：

- `cmd`、PowerShell、别名、大小写和转义可能影响黑名单匹配。

回退：

- 匹配前做大小写归一化和空白归一化。
- 覆盖常见 Windows 和 POSIX 高危模式。
- 不承诺完整 shell 解析。

## 迁移策略

1. 保留现有工具接口和 Provider 接口。
2. 增加权限模块和默认权限管理器。
3. 扩展 `ToolExecutor` 构造参数，默认保持可用。
4. CLI 增加 `--permission-mode` 参数。
5. TUI 增加权限确认输入流程。
6. `.gitignore` 排除本地权限文件。
7. README 补充权限配置示例和模式说明。
8. 添加权限相关测试，再跑全量测试和端到端验收。
