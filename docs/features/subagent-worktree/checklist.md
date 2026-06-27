# SubAgent Worktree 隔离验收清单

## 配置与安全

- [x] `isolation` 缺省为 `none`，`worktree` 可解析，非法值安全回退并警告。
- [x] 合法名称 `feature/api-1` 通过并映射到受管根目录。
- [x] `.`、`..`、空段、绝对路径、盘符、反斜杠、控制字符、超长名称全部拒绝。
- [x] `.monkeycode/worktrees/` 和状态目录不被 Git 追踪。
- [x] 未显式配置时不复制 `.env`、`config.yaml` 或其他秘密文件。

## 创建与恢复

- [x] 新 Worktree 从调用时当前 `HEAD` 创建独立临时分支。
- [x] 两个不同名称可并行创建，同名创建被串行化。
- [x] 已存在目录且元数据匹配时恢复过程不调用 Git。
- [x] 已存在目录但元数据缺失、版本错误或路径不匹配时拒绝。
- [x] 创建或初始化失败只回滚本次资源。

## 环境初始化

- [x] 显式 copy 路径复制到相同相对位置。
- [x] `include_ignored` glob 只复制匹配且位于主目录内的内容。
- [x] Unix 依赖目录使用 symlink。
- [x] Windows symlink 权限不足时使用 Junction；Junction 失败则中止。
- [x] hooks 仅在配置后对当前 Worktree 生效。
- [x] 任意源或目标路径逃逸都被拒绝。

## Agent 隔离

- [x] `isolation: none` 的前后台 Agent 沿用主工作目录。
- [x] `isolation: worktree` 的前后台 Agent 使用独立绝对工作目录。
- [x] 主进程 cwd 在子 Agent 生命周期前后保持不变。
- [x] 文件、搜索、编辑、命令、hooks 和项目指令都以隔离目录为根。
- [x] 隔离提示包含主仓库、Worktree、分支及禁止越界说明。
- [x] 两个 Agent 并行修改同一路径时彼此和主目录互不影响。
- [x] 路径相关缓存、上下文归档和记忆不会跨 Worktree 复用。

## 退出保护

- [x] 干净且无新增 commit 的 Worktree 自动删除目录、元数据和分支。
- [x] 未提交修改或未跟踪文件导致保留，并报告原因。
- [x] 新增 commit 未被任何远程跟踪分支包含时保留。
- [x] 无 remote 时任何新增 commit 都视为未推送。
- [x] Git 检查失败时保留，不进行强制删除。
- [x] 前台完成、后台完成、失败和取消都执行相同退出检查。
- [x] TaskGet 可见 Worktree 路径、分支和 cleanup 状态。

## 过期清理

- [x] 未满 24 小时和活动 lease 不被处理。
- [x] 过期条目必须依次通过路径、元数据、Git 三层过滤。
- [x] 任一过滤失败时不删除目录或分支。
- [x] 安全过期条目删除目录、元数据和临时分支。
- [x] cleaner 启停不阻塞 MonkeyCode 正常退出。

## 自动化验证

- [x] `python -m compileall -q monkeycode tests` 通过。
- [x] Worktree 新增测试全部通过。
- [x] `pytest tests -q` 完整通过。
- [x] `git diff --check` 通过。
- [x] MonkeyCode 可正常启动，未隔离对话和工具调用无回归。

## 端到端场景

- [x] 在临时 Git 仓库从当前 `HEAD` 启动两个 `isolation: worktree` 子 Agent。
- [x] 两个 Agent 在各自目录修改同名文件，内容互不相同，主目录保持原样。
- [x] 一个 Agent 保持脏修改后退出，目录被保留且结果包含路径和原因。
- [x] 另一个 Agent 不产生变更后退出，目录和临时分支被自动删除。
- [x] 构造超过 24 小时的干净遗留目录，cleaner 通过三层校验后安全删除。
