# MonkeyCode 项目协作说明

## 项目背景

MonkeyCode 是一个使用 Python 实现的终端 AI 编程助手，目标形态类似 Claude Code。

## 语言

* 默认使用中文回答用户。
* 代码注释默认使用中文。
* 路径、命令、模型名、API 名称、包名、错误信息等技术字符串保持原文。

## 测试

开发完功能后，必须端到端测试：

1. 启动 MonkeyCode。
2. 输入一段真实的对话请求。
3. 观察 MonkeyCode 是否正确调用工具、生成回复。
4. 对照当前功能目录中的 `checklist.md` 逐项验收，例如 `docs/features/subagent-worktree/checklist.md`。

## Agent skills

### Issue tracker

Issues 和 PRD 使用仓库内的本地 Markdown，存放在 `.scratch/<feature>/`。详见 `docs/agents/issue-tracker.md`。

### Triage labels

Triage 使用中文状态词 `待评估`、`待补充`、`可交Agent`、`需人工`、`不处理`。详见 `docs/agents/triage-labels.md`。

### Domain docs

仓库采用 single-context 布局，领域说明位于根目录 `CONTEXT.md`，架构决策位于 `docs/adr/`；文件不存在时静默继续。详见 `docs/agents/domain.md`。
