# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手，目标形态类似 Claude Code。启动后会进入交互式终端界面，调用配置中的 LLM 后端，并流式打印回复。

当前阶段支持多轮对话、Agent Loop、工具调用、Plan Mode、结构化系统提示和五层权限系统。

## 安装

```powershell
python -m pip install -e ".[dev]"
```

## 配置

复制 `configs/example.openai.yaml` 或 `configs/example.anthropic.yaml`，填入真实 `api_key`。

核心字段：

- `protocol`: `openai` 或 `anthropic`
- `model`: 模型名称
- `base_url`: API 地址
- `api_key`: 认证密钥

## 启动

```powershell
python -m monkeycode --config path\to\config.yaml
```

或：

```powershell
monkeycode --config path\to\config.yaml
```

权限模式可通过启动参数切换：

```powershell
python -m monkeycode --permission-mode default
python -m monkeycode --permission-mode strict
python -m monkeycode --permission-mode allow
```

未传 `--permission-mode` 时默认使用 `default`。

退出命令：

- `/exit`
- `/quit`
- `exit`
- `quit`

## Agent Loop

MonkeyCode 会执行模型请求的工具调用，再把结构化结果回灌给模型。只要模型继续请求工具，Agent Loop 就会继续推进；当模型输出最终文本且不再请求工具时，本轮任务结束。

停止条件：

- 模型输出最终回复
- 达到 `max_iterations` 迭代上限
- 用户取消
- 连续请求未知工具达到上限
- Provider 或流式解析出错

终端只展示关键进度，例如工具开始、完成、失败和最终回复，不打印完整内部 JSON、认证头或 API key。

## 模式命令

- `/plan`: 切换到计划模式，只允许读类工具，适合先分析项目并生成计划。
- `/do`: 切换回执行模式，允许完整工具集参与实际修改。
- `/cancel`: 取消当前可取消的 Agent Loop 检查点，让终端回到输入状态。

计划模式下允许：

- `read_file`
- `find_files`
- `search_code`

计划模式下拒绝：

- `write_file`
- `edit_file`
- `run_command`

## 工具能力

内置六个核心工具：

- `read_file`: 读取工作区内文本文件。
- `write_file`: 创建或覆盖工作区内文本文件。
- `edit_file`: 按原文唯一匹配替换文件内容。
- `run_command`: 在工作区内执行命令并返回 `stdout`、`stderr`、`exit_code` 和超时状态。
- `find_files`: 按 glob 模式查找工作区内文件。
- `search_code`: 搜索工作区内文本文件内容，返回文件、行号和匹配行。

所有文件和搜索工具都限制在当前工作区内。命令工具的 `cwd` 也固定为当前工作区，并带有超时控制。

## 权限系统

MonkeyCode 在真实工具执行前经过五层权限判断：

1. 危险命令黑名单：硬拦截高危命令，例如 `rm -rf /`、`rm -rf C:\`、`Remove-Item -Recurse -Force C:\Windows`、`format C:`、磁盘分区清空等。
2. 路径沙箱：文件读写、编辑和可识别路径参数必须解析真实路径后仍位于当前 workspace 内，防止 `..` 和 symlink 逃逸。
3. 规则引擎：按工具名和目标模式匹配 `allow` 或 `deny`。
4. 权限模式：决定没有规则命中时如何处理。
5. 人在回路：需要确认时由 TUI 询问用户。

黑名单和路径沙箱是硬边界，不能被配置规则、`allow` 权限模式或人工确认绕过。

### 权限模式

- `strict`: 读类工具默认允许，写文件和命令在无明确规则时需要人工确认。
- `default`: 默认模式；读类工具默认允许，写文件和命令在无明确规则时需要人工确认。
- `allow`: 没有规则命中时直接允许普通工具调用，但仍然遵守黑名单、路径沙箱和显式 `deny` 规则。

非交互输入或 EOF 场景下，所有需要人工确认的操作默认拒绝。

### 权限配置路径

规则按优先级从高到低加载：

- 会话级临时规则：只存在内存中。
- 本地级：`<workspace>/.monkeycode/permissions.local.yaml`
- 项目级：`<workspace>/monkeycode.permissions.yaml`
- 用户级：`~/.monkeycode/permissions.yaml`

永久允许默认写入本地级 `.monkeycode/permissions.local.yaml`，该文件已加入 `.gitignore`。

### 规则格式

最小 YAML 示例：

```yaml
rules:
  run_command(git *): allow
  run_command(rm *): deny
  write_file(*.env): deny
```

规则键格式为 `工具名(模式)`，结果只能是 `allow` 或 `deny`。模式支持精确匹配和 glob 匹配，例如 `run_command(git *)` 可以匹配 `git status`。

### 人工确认选项

当规则没有明确命中且权限模式要求确认时，TUI 会展示工具名、目标、当前权限模式和风险说明，然后等待输入：

- `y`: 本次允许，只影响当前工具调用。
- `s`: 本会话允许，会写入内存规则，后续同目标调用不再询问。
- `p`: 永久允许，写入 `<workspace>/.monkeycode/permissions.local.yaml`。
- `n`: 拒绝，返回结构化工具失败结果，Agent Loop 可继续调整策略。

## 当前边界

当前不支持：

- 网络请求限制
- 资源配额
- 审计日志
- 上下文压缩
- Git 专用工具、浏览器工具、网络搜索工具或外部服务工具
- 长期记忆、向量索引、RAG 或代码语义索引
