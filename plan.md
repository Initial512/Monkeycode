# SubAgent Worktree 隔离技术计划

## 架构概览

新增独立 `worktree` 包负责安全名称、Git 适配、环境初始化、租约、退出保护和过期清理。`AgentTool` 在构造子运行时前申请 Worktree lease，并把 lease 的绝对目录传给新的子 `ToolExecutor`、`AgentRunner`、hooks、MCP/工具上下文和记忆实例。lease 在前台执行和后台线程的 `finally` 中统一释放。

## 组件

### 配置

- `AppConfig` 新增 `WorktreeConfig`：
  - `enabled=True`
  - `root=".monkeycode/worktrees"`
  - `ttl_hours=24`
  - `copy_paths=[]`
  - `link_dirs=[]`
  - `include_ignored=[]`
  - `hooks_path=None`
- 配置解析拒绝绝对目标、父级逃逸和错误类型。

### 安全名称

- `validate_worktree_name` 返回规范化的 POSIX 风格相对名称。
- 总长 96、段长 32，段正则 `[A-Za-z0-9][A-Za-z0-9._-]{0,31}`。
- `resolve_managed_path` 在 Windows 使用 `normcase` 后确认目标位于管理根目录。

### 生命周期管理器

- `WorktreeManager` 持有仓库根、配置、Git runner、时钟和进程内租约表。
- `create_or_recover(name)`：
  - 在名称级锁内检查目录；
  - 目录存在时仅读取状态元数据并返回恢复 lease；
  - 目录不存在时执行 `git worktree add -b monkeycode/worktree/<name> <path> HEAD`；
  - 写入状态元数据并执行初始化；
  - 失败时只回滚本次创建的资源。
- 状态元数据存放于 `.monkeycode/worktree-state/<name>.json`，包含 schema version、名称、仓库根、Worktree 路径、分支、基线 commit、创建/最后使用时间。
- `WorktreeLease.release()` 调用退出保护并返回 `CleanupOutcome`。

### Git 适配

- 所有命令通过 `subprocess.run([...], cwd=..., shell=False)`。
- 提供仓库检测、HEAD、worktree add/remove、status porcelain、基线后 commits、remote refs 包含判断、分支删除和 per-worktree hooks 配置。
- 未推送判断：列出 `base..HEAD`；每个 commit 必须至少被一个 `refs/remotes/*` 包含，否则保护。
- 无 remote 且存在新增 commit 时直接保护。

### 环境初始化

- 复制规则和忽略文件规则统一通过安全相对路径解析。
- glob 结果逐项验证源、目标边界；目录递归复制不跟随符号链接逃逸。
- 链接目录在 Unix 使用 `os.symlink(..., target_is_directory=True)`；Windows 失败后调用不经过 shell 的 Junction 创建适配器。
- hooks 路径解析为主仓库内绝对路径，使用 worktree-scoped Git config。

### Agent 集成

- `Definition` 新增 `isolation`；parser 接受 `none/worktree`，非法值警告并回退 `none`。
- `AgentTool` 根据 definition 申请 lease，使用 lease path 构造完全独立的子执行器和 `AgentRunner`。
- 子运行时 `workspace_root`、context archiver、project instructions 和 `MemoryStore` 都绑定规范化绝对路径。
- 系统提示追加 `<worktree_isolation>` 块。
- `_SubAgentRunner` 持有可选 lease，在 `run_to_completion` 的 `finally` 中释放，并把保留/清理信息附加到结果。
- `BackgroundTask` 记录 `workspace_path`、`branch` 和 `cleanup` 状态，TaskGet 可观察。

### 后台清理

- `WorktreeCleaner` 以 daemon 线程定期扫描状态目录，默认间隔一小时。
- 只处理 `last_used_at` 超过 TTL 的记录。
- 路径、元数据、活动租约、Git 状态按顺序验证；失败仅记录。
- CLI/TUI 启动时创建 manager/cleaner，关闭时停止 cleaner，不等待长时间 Git 操作。

## 数据流

1. 主 Agent 调用 `Agent`。
2. Catalog 返回带 isolation 的 Definition。
3. AgentTool 生成安全名称并向 WorktreeManager 申请 lease。
4. Manager 创建/恢复目录并初始化环境。
5. AgentTool 用 lease path 构造子工具执行器、运行时、指令和记忆。
6. 子 Agent 的所有工具通过绑定目录的 ToolContext 执行。
7. 子 Agent 结束后 lease 检查状态：安全则删除，否则保留并报告。
8. 后台 cleaner 独立处理崩溃遗留且过期的受管目录。

## 关键决策

- 不使用 `chdir`，避免并行线程共享进程 cwd。
- 快速恢复完全不调用 Git，满足低成本恢复与可测试性；Git 完整性在使用前的正常路径和退出阶段检查。
- 元数据放在 Worktree 外的受管状态目录，避免制造未跟踪文件。
- 不自动复制 `.env`，避免秘密扩散。
- 不强制清理，任何不确定状态都选择保留。
- Windows Junction 仅用于显式依赖目录，禁止退化为昂贵复制。

## 风险与回退

- Windows Junction/API 差异：封装平台适配器并以 mock 测试；失败中止初始化。
- Git 版本不支持 worktree-scoped config：返回明确错误并保留目录，不改共享 hooks。
- 进程崩溃留下分支/目录：状态元数据和 24 小时 cleaner 恢复。
- 子 Agent 结果在清理阶段失败：保留原任务结果，并附加 cleanup warning。
- 功能可通过 `worktree.enabled=false` 回退；未声明 isolation 的角色不受影响。
