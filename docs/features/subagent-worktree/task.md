# SubAgent Worktree 隔离任务

## 文件范围

- 新增 `monkeycode/worktree/`：名称、模型、Git、初始化、管理器、清理器。
- 修改配置、subagent definition/parser、AgentTool、task manager、CLI/TUI 生命周期。
- 修改 `.gitignore`。
- 新增 Worktree 单元、集成和端到端测试。

## 任务顺序

### 1. 配置与安全名称

- 增加 `WorktreeConfig` 和 YAML 解析。
- 实现名称校验、管理路径和状态路径解析。
- 添加跨平台路径遍历、长度、字符集和 Windows 盘符测试。
- 验证：配置与安全名称测试全部通过。

### 2. Git 与状态模型

- 定义 Worktree metadata、lease、cleanup outcome。
- 实现参数数组式 Git runner 和 worktree/status/remote/branch 操作。
- 实现原子状态写入和严格恢复匹配。
- 验证：临时 Git 仓库中创建、恢复、状态与分支操作测试通过。

### 3. 环境初始化

- 实现显式复制、忽略文件 glob、依赖目录链接和 hooks 配置。
- 实现 Unix symlink 与 Windows Junction 回退。
- 覆盖源/目标逃逸、秘密文件默认不复制和初始化失败回滚。
- 验证：平台适配 mock 与真实临时目录测试通过。

### 4. 生命周期与保护

- 实现名称级锁、活动 lease、创建/恢复/释放。
- 实现脏状态、未跟踪文件、未推送 commit 和未知 Git 状态保护。
- 实现安全 worktree remove 和临时分支删除。
- 验证：干净自动删除，脏目录/无 remote 新 commit 保留。

### 5. 子 Agent 集成

- parser/Definition 增加 `isolation`。
- AgentTool 注入 WorktreeManager，并用 lease path 构造子运行时。
- 为子 Agent 创建目录绑定的 ToolExecutor、AgentRunner、MemoryStore 和隔离提示。
- 前台、后台、失败、取消路径统一释放 lease。
- TaskGet 暴露工作目录、分支和 cleanup 结果。
- 验证：前后台 Agent 集成测试和工具 cwd 断言通过。

### 6. 过期清理

- 实现 TTL 扫描、三层过滤、活动 lease 跳过和 daemon 生命周期。
- 接入 CLI/TUI 启停。
- 验证：假时钟测试覆盖过期、未过期、元数据不匹配、脏目录和未推送 commit。

### 7. 回归与验收

- 运行编译、完整测试和 `git diff --check`。
- 启动 MonkeyCode，验证未隔离 Agent 行为不变。
- 在临时 Git fixture 中并发启动两个隔离 Agent，验证目录、分支、文件内容和清理保护。
- 按 `checklist.md` 逐项记录实际证据。

## 依赖关系

- 任务 2 依赖任务 1。
- 任务 3、4 依赖任务 2。
- 任务 5 依赖任务 1-4。
- 任务 6 依赖任务 4。
- 任务 7 依赖全部实现任务。

## 建议提交点

1. 配置、安全名称和 Git 基础。
2. 初始化、生命周期和清理保护。
3. Agent 集成与完整测试。
