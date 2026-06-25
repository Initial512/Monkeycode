# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手。启动后进入交互式终端界面，调用配置中的 LLM 后端，并流式打印回复。

当前阶段支持 Agent Loop：模型可以在一次用户请求中多轮调用工具、观察结果、调整下一步，直到输出最终回答或触发停止条件。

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

退出命令：

- `/exit`
- `/quit`
- `exit`
- `quit`

## Agent Loop

MonkeyCode 会把模型请求的工具调用执行掉，再把结构化结果回灌给模型。只要模型继续请求工具，Agent Loop 就会继续推进；当模型输出最终文本且不再请求工具时，本轮任务结束。

停止条件：

- 模型输出最终回答
- 达到 `max_iterations` 迭代上限
- 用户取消
- 连续请求未知工具达到上限
- Provider 或流式解析出错

终端输出只展示关键进度，例如工具开始、完成、失败和最终回答，不打印完整内部 JSON、认证头或 API key。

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

## 当前边界

当前不支持：

- 权限确认系统
- 上下文压缩
- Git 专用工具、浏览器工具、网络搜索工具或外部服务工具
- 长期记忆、向量索引、RAG 或代码语义索引
