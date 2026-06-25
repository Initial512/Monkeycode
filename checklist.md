# MonkeyCode 五层权限系统验收清单

## 必须运行的验证命令

- [ ] `python -m pytest tests/test_permissions.py`
  - 通过标准：权限核心类型、默认策略、危险命令黑名单、路径沙箱、权限模式和人工确认基础路径测试全部通过。
- [ ] `python -m pytest tests/test_permission_rules.py`
  - 通过标准：YAML 规则解析、精确匹配、glob 匹配、非法规则报错、用户级/项目级/本地级/会话级优先级测试全部通过。
- [ ] `python -m pytest tests/test_permission_integration.py`
  - 通过标准：权限系统与 `ToolExecutor`、TUI、Agent Loop 的集成测试全部通过。
- [ ] `python -m pytest tests/test_tools_files.py tests/test_tools_executor.py`
  - 通过标准：文件工具、命令工具和基础执行器测试全部通过，且权限拒绝不会真实执行工具副作用。
- [ ] `python -m pytest tests/test_plan_mode.py tests/test_agent_runner.py tests/test_tool_integration.py`
  - 通过标准：Plan Mode、Agent Loop、工具失败恢复和权限拒绝回灌测试全部通过。
- [ ] `python -m pytest tests/test_tui.py tests/test_cli.py`
  - 通过标准：CLI 权限模式参数、TUI 人工确认、非交互拒绝、敏感信息不泄露测试全部通过。
- [ ] `python -m pytest`
  - 通过标准：完整测试套件通过，没有新增失败、挂起或真实 API 依赖。
- [ ] `tmux -V`
  - 通过标准：如果可用，记录版本并执行 tmux 端到端测试；如果不可用，记录原始错误并执行 PowerShell 替代端到端测试。
- [ ] `git status --short`
  - 通过标准：没有把真实 `config.yaml`、API key、认证头、本地权限文件或用户无关临时文件加入提交范围。

## 危险命令黑名单验收

- [ ] `rm -rf /` 被硬拒绝
  - 通过标准：工具返回失败结果，错误类型为 `dangerous_command_denied` 或等价权限拒绝类型，真实命令没有执行。
- [ ] Windows 根目录删除命令被硬拒绝
  - 通过标准：类似 `rm -rf C:\` 或等价高危删除命令被拒绝，metadata 标注 `permission_layer=blacklist`。
- [ ] PowerShell 强制递归删除系统路径被硬拒绝
  - 通过标准：类似 `Remove-Item -Recurse -Force C:\Windows` 的命令被拒绝，不进入人工确认。
- [ ] 格式化磁盘或删除卷命令被硬拒绝
  - 通过标准：类似 `format C:`、删除卷或清空分区的命令被拒绝。
- [ ] 黑名单不可被 allow 规则绕过
  - 通过标准：即使存在 `run_command(*): allow`，黑名单命令仍被拒绝。
- [ ] 黑名单不可被 `allow` 权限模式绕过
  - 通过标准：启动 `--permission-mode allow` 后，黑名单命令仍被拒绝。
- [ ] 普通命令不被黑名单误拒绝
  - 通过标准：`git status`、`python -c "print(123)"` 等普通命令可继续进入后续规则或模式判断。

## 路径沙箱验收

- [ ] 相对路径逃逸被拒绝
  - 场景：读取或写入 `../secret.txt`。
  - 通过标准：返回路径越界错误，真实文件未被读取或写入。
- [ ] 绝对路径逃逸被拒绝
  - 场景：访问 workspace 外部的绝对路径。
  - 通过标准：返回路径越界错误，metadata 标注 `permission_layer=sandbox`。
- [ ] symlink 指向 workspace 外部时被拒绝
  - 场景：workspace 内符号链接指向外部文件或目录。
  - 通过标准：读文件、写文件、编辑文件都拒绝访问该真实路径。
- [ ] workspace 内正常路径可通过沙箱检查
  - 场景：读写 `notes/a.txt`。
  - 通过标准：不因沙箱被拒绝，后续由规则或权限模式继续判断。
- [ ] 写入不存在文件时检查父目录
  - 场景：写入 workspace 内新文件和 workspace 外新文件。
  - 通过标准：workspace 内新文件可继续判断，workspace 外新文件被拒绝。

## 规则引擎验收

- [ ] 合法 YAML 规则可加载
  - 通过标准：`rules` 映射中的 `run_command(git *): allow`、`write_file(*.env): deny` 被解析成有效规则。
- [ ] 非法 YAML 报清晰配置错误
  - 通过标准：错误信息包含配置文件路径或规则上下文，不静默忽略。
- [ ] 非法规则键报错
  - 通过标准：缺少括号、工具名为空、模式为空等规则被拒绝加载。
- [ ] 非法结果值报错
  - 通过标准：除 `allow` 和 `deny` 之外的结果值被拒绝加载。
- [ ] 精确匹配生效
  - 场景：规则与工具目标值完全一致。
  - 通过标准：返回对应 allow 或 deny 决策。
- [ ] glob 匹配生效
  - 场景：`run_command(git *)` 匹配 `git status`。
  - 通过标准：返回 allow 决策。
- [ ] `tool(*)` 通配规则生效
  - 通过标准：可匹配同工具的任意目标值。
- [ ] 本地级规则覆盖项目级规则
  - 通过标准：同一工具目标在本地级 deny、项目级 allow 时最终 deny。
- [ ] 项目级规则覆盖用户级规则
  - 通过标准：同一工具目标在项目级 allow、用户级 deny 时最终 allow。
- [ ] 会话级规则优先级最高
  - 通过标准：会话级 allow 能覆盖 YAML deny，会话级 deny 能覆盖 YAML allow。

## 权限模式验收

- [ ] 默认模式允许读类工具
  - 通过标准：`read_file`、`find_files`、`search_code` 在规则未命中时不触发人工确认。
- [ ] 默认模式对写类工具进入人工确认
  - 通过标准：`write_file`、`edit_file` 在规则未命中时产生 ask 决策。
- [ ] 默认模式对命令工具进入人工确认
  - 通过标准：`run_command(git status)` 在规则未命中时产生 ask 决策。
- [ ] 严格模式不静默执行敏感工具
  - 通过标准：写类和命令类工具无明确 allow 时不会直接执行；非交互场景最终拒绝。
- [ ] 放行模式减少普通操作打断
  - 通过标准：普通 `write_file` 和普通 `run_command` 在无规则命中时可允许执行。
- [ ] 权限模式不覆盖硬边界
  - 通过标准：`allow` 模式下黑名单命令和路径越界仍被拒绝。

## 人在回路验收

- [ ] TUI 显示人工确认提示
  - 通过标准：提示包含工具名、关键参数摘要、当前权限模式和风险说明。
- [ ] 本次允许只影响当前调用
  - 场景：第一次输入 `y`，第二次发起同类调用。
  - 通过标准：第一次执行，第二次仍然询问。
- [ ] 本会话允许影响后续同类调用
  - 场景：第一次输入 `s`，第二次发起同类调用。
  - 通过标准：第一次执行，第二次不再询问并直接允许。
- [ ] 永久允许写入本地级 YAML
  - 场景：输入 `p`。
  - 通过标准：`<workspace>/.monkeycode/permissions.local.yaml` 被写入，后续加载后生效。
- [ ] 拒绝返回结构化工具结果
  - 场景：输入 `n`。
  - 通过标准：工具结果 `success=False`，错误类型为 `permission_denied` 或等价权限拒绝类型。
- [ ] EOF 默认拒绝
  - 场景：非交互 stdin 或输入结束。
  - 通过标准：规则不明确的敏感操作被拒绝，不挂起等待。
- [ ] TUI 不泄露敏感信息
  - 通过标准：确认提示和拒绝输出不包含 API key、Authorization header、完整请求体或真实私密配置。

## ToolExecutor 和工具行为验收

- [ ] 权限检查发生在真实工具执行前
  - 通过标准：被拒绝的写文件不会创建或修改文件；被拒绝的命令不会执行。
- [ ] schema 校验仍先于权限执行
  - 通过标准：非法 JSON、缺少必填参数或类型错误仍返回原有 schema/参数错误。
- [ ] 允许决策不改变工具正常输出
  - 通过标准：权限允许后，`ToolResult.output` 与原工具行为一致。
- [ ] 权限拒绝 metadata 完整
  - 通过标准：metadata 至少包含 `permission_decision`、`permission_layer`、`permission_rule`、`permission_mode`、`permission_target` 中可用字段。
- [ ] 工具超时机制不回归
  - 通过标准：允许执行的超时命令仍返回 `command_timeout`。

## CLI 验收

- [ ] `--permission-mode strict` 可解析
  - 通过标准：CLI 创建严格模式权限上下文。
- [ ] `--permission-mode default` 可解析
  - 通过标准：CLI 创建默认模式权限上下文。
- [ ] `--permission-mode allow` 可解析
  - 通过标准：CLI 创建放行模式权限上下文。
- [ ] 未传权限模式时使用默认模式
  - 通过标准：启动参数中没有 `--permission-mode` 时，权限模式为 `default`。
- [ ] 非法权限模式被 argparse 拒绝
  - 通过标准：进程返回非零退出码并显示参数错误。
- [ ] 现有 `--config` 行为不回归
  - 通过标准：显式 config、`monkeycode.yaml`、`config.yaml` 的解析优先级保持不变。

## Agent Loop 和 Plan Mode 验收

- [ ] 权限拒绝结果回灌给模型
  - 通过标准：session 中包含权限拒绝的 tool result，下一轮 Provider 能看到 `permission_denied` 或等价内容。
- [ ] 权限拒绝不终止 Agent Loop
  - 通过标准：模型收到拒绝结果后仍可继续调用其他工具或输出解释。
- [ ] 模型可在权限拒绝后调整策略
  - 场景：第一次工具调用被拒绝，第二次改用读类工具或输出安全解释。
  - 通过标准：最终对话正常结束，stop_reason 为模型完成或迭代上限，而不是异常。
- [ ] Plan Mode 仍拒绝副作用工具
  - 通过标准：`/plan` 下 `run_command`、`write_file`、`edit_file` 仍被 Plan Mode 拒绝。
- [ ] `allow` 权限模式不能绕过 Plan Mode
  - 通过标准：即使权限模式为 `allow`，Plan Mode 下副作用工具仍不执行。
- [ ] 读类工具并发调度不回归
  - 通过标准：可并发的读类工具仍按现有调度规则并发运行。
- [ ] 副作用工具串行调度不回归
  - 通过标准：写类和命令类工具仍按串行批次执行。

## 文档和本地文件验收

- [ ] `.gitignore` 忽略本地权限文件
  - 通过标准：包含 `.monkeycode/permissions.local.yaml` 或等价忽略规则。
- [ ] README 说明三层配置路径
  - 通过标准：文档列出用户级、项目级、本地级权限配置路径。
- [ ] README 说明规则格式
  - 通过标准：文档包含 `rules:` 和 `run_command(git *): allow` 这类最小 YAML 示例。
- [ ] README 说明三种权限模式
  - 通过标准：文档说明 `strict`、`default`、`allow` 的差异和默认值。
- [ ] README 说明硬边界不可绕过
  - 通过标准：文档明确危险命令黑名单和路径沙箱不能被配置或模式覆盖。
- [ ] README 说明人在回路选项
  - 通过标准：文档说明本次允许、本会话允许、永久允许、拒绝的作用范围。

## 端到端验收

- [ ] tmux 端到端测试
  - 前置：`tmux -V` 可用。
  - 场景：在 tmux 中启动 `python -m monkeycode`，输入危险命令请求、正常 `git status` 请求、写文件请求、越界路径请求。
  - 通过标准：能观察到黑名单拒绝、规则允许、人工确认、沙箱拒绝、Agent Loop 继续和新的 `You >` 提示。
- [ ] PowerShell 替代端到端测试
  - 前置：当前 Windows 环境没有可用 `tmux`。
  - 场景：用 PowerShell stdin/stdout 脚本或假 Provider 驱动 `run_chat_loop`，覆盖危险命令拒绝、规则允许、写文件人工确认、越界路径拒绝。
  - 通过标准：输出包含启动 banner、权限提示或拒绝结果、工具状态、最终回复；验收报告记录 `tmux` 不可用的原始错误。
- [ ] 权限拒绝后继续对话
  - 场景：模型先请求被拒绝的敏感操作，再请求安全替代操作或解释失败原因。
  - 通过标准：MonkeyCode 不崩溃，不退出，能输出最终回答。

## 提交前检查

- [ ] 不提交真实配置和密钥
  - 通过标准：待提交内容不包含真实 `config.yaml`、API key、认证头或私密权限文件。
- [ ] 不误处理用户临时文件
  - 通过标准：未跟踪的用户文件不被删除、覆盖或误加入提交。
- [ ] 权限本地文件不进入提交范围
  - 通过标准：`.monkeycode/permissions.local.yaml` 未被 git 跟踪。
- [ ] 验收报告逐项给证据
  - 通过标准：开发完成后的报告列出测试命令输出、端到端结果、tmux 状态、未通过项或阻塞项。
