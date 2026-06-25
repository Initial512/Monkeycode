# MonkeyCode 五层权限系统任务拆解

## 文件范围

本阶段预计新增或修改以下文件：

- `monkeycode/permissions.py`
- `monkeycode/tools/base.py`
- `monkeycode/tools/executor.py`
- `monkeycode/tools/workspace.py`
- `monkeycode/tools/__init__.py`
- `monkeycode/cli.py`
- `monkeycode/tui.py`
- `monkeycode/events.py`
- `monkeycode/tool_scheduler.py`
- `.gitignore`
- `README.md`
- `tests/test_permissions.py`
- `tests/test_permission_rules.py`
- `tests/test_permission_integration.py`
- `tests/test_tools_files.py`
- `tests/test_tools_executor.py`
- `tests/test_tool_integration.py`
- `tests/test_tui.py`
- `tests/test_cli.py`
- `tests/test_plan_mode.py`

如果实现时发现现有文件更适合承载某个职责，可以在不扩大 `spec.md` 和 `plan.md` 范围的前提下调整，但必须保持权限系统行为不变。

## 任务 1：建立权限核心类型和默认策略

步骤：

1. 新增权限模块，定义权限模式、权限动作、权限层级、人工确认结果等枚举或等价常量。
2. 定义权限请求结构，包含工具名、已解析参数、工具策略、workspace、匹配目标和风险摘要。
3. 定义权限决策结构，包含动作、原因、层级、命中规则、权限模式和 metadata。
4. 定义默认拒绝的确认器，用于非交互和测试场景。
5. 定义把权限拒绝转换成 `ToolResult` 的公共方法，统一写入权限 metadata。

验证方式：

- 新增测试断言默认权限模式为 `default`。
- 新增测试断言权限拒绝结果包含 `success=False`、权限错误类型和权限 metadata。
- 运行 `python -m pytest tests/test_permissions.py`。

依赖关系：无。

## 任务 2：实现危险命令黑名单

步骤：

1. 在权限模块中新增危险命令匹配器。
2. 匹配前对命令做大小写归一化和空白归一化。
3. 增加 POSIX 高危模式，例如递归删除根目录或系统目录。
4. 增加 Windows / PowerShell 高危模式，例如强制递归删除系统目录、用户主目录、格式化或删除卷。
5. 命中黑名单时返回硬拒绝决策，层级标记为 `blacklist`。
6. 确保黑名单拒绝不进入规则匹配、权限模式和人工确认。

验证方式：

- 测试 `rm -rf /`、`rm -rf C:\`、PowerShell `Remove-Item -Recurse -Force C:\Windows`、`format C:` 等命令被拒绝。
- 测试即使存在 allow 规则或 `allow` 权限模式，黑名单命令仍被拒绝。
- 测试普通命令不会被黑名单误拒绝。
- 运行 `python -m pytest tests/test_permissions.py`。

依赖关系：依赖任务 1。

## 任务 3：实现规则解析、匹配和分层加载

步骤：

1. 实现 `tool(pattern)` 规则键解析。
2. 校验规则结果只能是 `allow` 或 `deny`。
3. 支持精确匹配和 glob 匹配。
4. 实现工具调用目标值归一化：命令工具使用 `command`，文件工具使用 `path`，搜索工具使用 `pattern` 或 `query`。
5. 实现用户级、项目级、本地级 YAML 读取，缺失文件视为无规则。
6. 实现本地级 > 项目级 > 用户级的查找优先级。
7. 实现会话级临时规则集合，并保证优先级高于所有 YAML 规则。
8. 对 YAML 语法错误、规则格式错误、非法结果值返回清晰配置错误。

验证方式：

- 测试合法 YAML 能加载为规则。
- 测试非法 YAML、非法规则键和非法结果值报错。
- 测试精确匹配、glob 匹配和 `tool(*)` 匹配。
- 测试本地级覆盖项目级、项目级覆盖用户级、会话级覆盖全部。
- 运行 `python -m pytest tests/test_permission_rules.py`。

依赖关系：依赖任务 1。

## 任务 4：实现路径沙箱前置检查

步骤：

1. 扩展或复用 `WorkspaceGuard`，确保所有路径检查先解析真实路径再做 workspace 前缀判断。
2. 在权限层识别文件类工具的 `path` 参数。
3. 对读文件、写文件、编辑文件中的路径做执行前检查。
4. 对不存在但即将写入的文件，检查其父目录真实路径位于 workspace 内。
5. 对搜索类工具保留当前 workspace 遍历限制，并为未来可选路径参数预留统一入口。
6. 路径越界时返回硬拒绝决策，层级标记为 `sandbox`。

验证方式：

- 测试 `../secret.txt` 被拒绝。
- 测试绝对路径指向 workspace 外被拒绝。
- 测试 symlink 指向 workspace 外时读写和编辑都被拒绝。
- 测试写入 workspace 内不存在文件仍可通过路径检查。
- 运行 `python -m pytest tests/test_permissions.py tests/test_tools_files.py`。

依赖关系：依赖任务 1。

## 任务 5：实现权限模式策略

步骤：

1. 实现 `strict`、`default`、`allow` 三种模式的未命中规则处理。
2. 使用现有 `ToolPolicy.category` 区分 read、write、command 和其他副作用工具。
3. `default` 模式下读类工具 allow，写类和命令类工具 ask。
4. `strict` 模式下读类工具 allow，写类和命令类工具 ask；非交互确认时最终 deny。
5. `allow` 模式下除黑名单和沙箱外 allow。
6. 确保权限模式不会覆盖黑名单和路径沙箱。

验证方式：

- 测试三种模式对读、写、命令工具的默认决策。
- 测试 `allow` 模式不能放行黑名单命令。
- 测试 `allow` 模式不能放行 workspace 外路径。
- 运行 `python -m pytest tests/test_permissions.py`。

依赖关系：依赖任务 1、任务 2、任务 4。

## 任务 6：实现 PermissionManager 决策流程

步骤：

1. 实现统一权限决策流程：黑名单、沙箱、会话规则、YAML 规则、权限模式、人工确认。
2. 将 allow 决策转换为继续执行。
3. 将 deny 决策转换为结构化 `ToolResult`。
4. 将 ask 决策交给确认器处理。
5. 处理本次允许：只允许当前调用。
6. 处理本会话允许：新增会话规则并允许当前调用。
7. 处理永久允许：写入本地级 YAML 并允许当前调用。
8. 处理拒绝或 EOF：返回权限拒绝工具结果。

验证方式：

- 测试五层判断顺序。
- 测试本次允许不产生规则。
- 测试本会话允许产生内存规则并影响下一次同类调用。
- 测试永久允许写入本地级 YAML。
- 测试人工拒绝返回 `permission_denied`。
- 运行 `python -m pytest tests/test_permissions.py tests/test_permission_rules.py`。

依赖关系：依赖任务 2、任务 3、任务 4、任务 5。

## 任务 7：接入 ToolExecutor 和默认工具创建流程

步骤：

1. 扩展 `ToolContext` 或 `ToolExecutor` 构造参数，携带权限管理器或权限上下文。
2. 在 `ToolExecutor.execute()` 中，schema 校验通过后、工具执行前调用权限管理器。
3. 权限允许时执行现有工具逻辑。
4. 权限拒绝时直接返回结构化 `ToolResult`，不调用真实工具。
5. 更新 `create_default_executor()`，支持传入权限模式、确认器和规则配置路径。
6. 保持未传权限参数时默认可用，并使用 `default` 权限模式。

验证方式：

- 测试被拒绝的工具不会真实执行。
- 测试 `run_command(git status)` 在 allow 规则下能执行。
- 测试 `write_file(.env)` 被 deny 规则拒绝且文件未创建。
- 测试现有工具 executor 基础测试仍通过。
- 运行 `python -m pytest tests/test_tools_executor.py tests/test_permission_integration.py`。

依赖关系：依赖任务 6。

## 任务 8：接入 CLI 权限模式和配置加载错误

步骤：

1. 为 CLI 增加 `--permission-mode strict|default|allow` 参数。
2. CLI 创建工具执行器时传入用户选择的权限模式。
3. CLI 让权限规则加载器使用当前工作目录作为 workspace。
4. 配置解析失败时打印清晰错误并返回非零退出码。
5. 保持现有 `--config` 行为不变。

验证方式：

- 测试 CLI parser 接受三种权限模式。
- 测试未传权限模式时默认值为 `default`。
- 测试非法权限模式由 argparse 拒绝。
- 测试权限规则配置错误会产生配置错误路径。
- 运行 `python -m pytest tests/test_cli.py tests/test_permission_rules.py`。

依赖关系：依赖任务 7。

## 任务 9：接入 TUI 人在回路确认

步骤：

1. 实现 TUI 确认器，从 `stdin` 读取确认选择并向 `stdout` 输出提示。
2. 提示展示工具名、关键参数摘要、当前权限模式和风险说明。
3. 支持 `y` 本次允许、`s` 本会话允许、`p` 永久允许、`n` 拒绝。
4. EOF、空输入或无法读取时默认拒绝。
5. 将 TUI 确认器传入默认工具执行器。
6. 权限拒绝时复用现有工具结果展示，不泄露 API key 或敏感配置。

验证方式：

- 测试用户输入 `y` 时当前调用执行，下一次仍会询问。
- 测试用户输入 `s` 时当前会话同类调用不再询问。
- 测试用户输入 `p` 时本地级 YAML 被写入。
- 测试用户输入 `n` 或 EOF 时工具拒绝。
- 测试 TUI 输出不包含 API key。
- 运行 `python -m pytest tests/test_tui.py tests/test_permission_integration.py`。

依赖关系：依赖任务 7。

## 任务 10：保持 Plan Mode 和 Agent Loop 恢复行为

步骤：

1. 确认 `ToolScheduler` 的 Plan Mode 拒绝仍发生在权限系统之前。
2. 测试 `allow` 权限模式不能绕过 Plan Mode。
3. 确保权限拒绝结果会被写回 session 作为 tool result。
4. 增加模型收到权限拒绝后第二轮改用其他工具或输出说明的集成测试。
5. 确保并发读工具仍可并发，副作用工具仍串行。

验证方式：

- 测试 Plan Mode 中 `run_command` 和 `write_file` 仍被拒绝。
- 测试权限拒绝后 provider 第二轮能看到 `permission_denied` 内容。
- 测试 Agent Loop 不因权限拒绝停止或抛异常。
- 运行 `python -m pytest tests/test_plan_mode.py tests/test_agent_runner.py tests/test_tool_integration.py`。

依赖关系：依赖任务 7。

## 任务 11：更新文档和本地权限文件忽略规则

步骤：

1. 更新 `.gitignore`，忽略 `.monkeycode/permissions.local.yaml`。
2. 更新 README，说明权限模式、三层配置路径、规则格式和人在回路选择。
3. 在 README 中说明危险命令黑名单和路径沙箱不可被配置绕过。
4. 在 README 中给出最小 YAML 示例。
5. 说明非交互场景下规则不明确的敏感操作默认拒绝。

验证方式：

- 检查 README 示例与实现规则格式一致。
- 检查 `.gitignore` 包含本地权限文件。
- 运行 `python -m pytest`，确认文档改动未影响测试。

依赖关系：依赖任务 8、任务 9。

## 任务 12：完整回归测试和端到端验收

步骤：

1. 运行完整测试套件。
2. 检查 `tmux -V` 是否可用。
3. 如果 tmux 可用，按 `AGENTS.md` 在 tmux 中启动 MonkeyCode 做端到端测试。
4. 如果 tmux 不可用，记录原始错误，并使用 PowerShell stdin/stdout 替代端到端测试。
5. 端到端覆盖危险命令拒绝、正常命令规则允许、写文件人工确认、越界路径拒绝、权限拒绝后 Agent Loop 继续。
6. 检查 `git status --short`，确认未误加入真实配置、API key 或无关临时文件。

验证方式：

- `python -m pytest` 通过。
- `tmux -V` 结果被记录。
- tmux 或 PowerShell 端到端验证有可复现步骤和观察结果。
- `git status --short` 只包含预期修改。

依赖关系：依赖任务 1 至任务 11。

## 建议提交点

1. 提交点一：权限核心类型、黑名单、规则解析和路径沙箱。
2. 提交点二：PermissionManager、ToolExecutor 集成和权限模式。
3. 提交点三：CLI、TUI 人在回路和永久规则写入。
4. 提交点四：Agent Loop/Plan Mode 回归、README、端到端验收。
