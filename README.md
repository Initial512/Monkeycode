# MonkeyCode

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手。本阶段只实现纯对话能力：启动后进入命令行交互界面，调用配置中的 LLM 后端，并流式打印回复。

本阶段不支持 tool use、文件操作、代码编辑、shell 命令执行、长期记忆或项目索引。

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
