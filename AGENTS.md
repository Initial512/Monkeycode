# MonkeyCode 项目协作说明

## 项目背景

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手，目标形态类似 Claude Code。

## 语言

* 默认使用中文回答用户。
* 代码注释默认使用中文。
* 路径、命令、模型名、API 名称、包名、错误信息等技术字符串保持原文。

## 测试

开发完功能后，必须使用 tmux 做端到端测试：

1. 在 tmux 中启动 MonkeyCode。
2. 输入一段真实的对话请求。
3. 观察 MonkeyCode 是否正确调用工具、生成回复。
4. 对照 checklist.md 逐项验收。

