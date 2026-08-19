# PR 自动审查与受控合并

`.github/workflows/auto-review.yml` 通过受信任的 `workflow_run` 链处理自动化开发 PR。审查和合并是两个独立开关：可以只留下真实 `APPROVED`，也可以在全部门禁再次通过后完成 squash merge。

## 可信流程

```text
tests 针对精确 head SHA 成功
    ↓ workflow_run（不 checkout PR 代码）
从默认分支读取策略
    ↓
检查作者、同仓来源、base、agent/ 分支、标题前缀、draft、head SHA
    ↓ COSMOS_AUTO_REVIEW_ENABLED=true
GitHub Actions App 对该 SHA 提交 APPROVE
    ↓ COSMOS_AUTO_MERGE_ENABLED=true
重新读取上游 run + 当前 PR + 当前 reviews
    ↓ 所有字段仍一致
gh pr merge --squash --match-head-commit <tested-sha>
    ↓
API 复核 merged=true 和 merge_commit_sha
```

有写权限的 job 从默认分支 API 读取 `config/auto-review-policy.json`，不 checkout 或执行 PR 分支内容。策略固定可信作者、`main` base、`agent/` head、`[auto-review]` 标题和 `squash` 方法。任何字段漂移、fork、draft、测试 run 不再成功、审批不属于精确 SHA 或 head 更新都会拒绝合并；流程不使用 `--admin` 绕过规则。

## 启用顺序

默认关闭。先把工作流合并到 `main`，再在 GitHub `Settings → Actions → General → Workflow permissions` 启用 **Allow GitHub Actions to create and approve pull requests**。

在 `Settings → Secrets and variables → Actions → Variables` 分阶段设置：

1. `COSMOS_AUTO_REVIEW_ENABLED=true`：仅自动审批，先用验证 PR 确认真实 `APPROVED`。
2. `COSMOS_AUTO_MERGE_ENABLED=true`：审批后允许受控 squash merge。

使用仓库 `GITHUB_TOKEN`，不需要作者 PAT。自动合并需要 workflow 的 `contents: write`，自动审查需要 `pull-requests: write`。仓库规则集仍应要求 `tests` 成功并限制 `main`；工作流不会绕过规则集。

## 端到端验证

从最新 `main` 创建 `agent/` 分支，PR 标题使用 `[auto-review]` 前缀并保持非 draft。验收必须同时检查：

- `tests` 对 PR 最终 SHA 成功；
- auto-review 日志中的上游 run、策略和二次 PR 复核均通过；
- Reviews 中存在对该 SHA 的 `APPROVED`；
- PR 显示 merged，记录 `merge_commit_sha`；
- 刷新 `origin/main` 后，合并提交确实可达，测试再次通过。

只看到 workflow 绿色、PR closed 或 HTTP 200 都不等于闭环完成。

本次验证只补充这份记录，不修改运行时代码或部署配置；验证 PR 保持 open，作为
自动审批链的长期审计样本。

验证前已复核仓库变量 `COSMOS_AUTO_REVIEW_ENABLED` 的值为 `true`。

## 停用与回滚

- 紧急停合并：把 `COSMOS_AUTO_MERGE_ENABLED` 改为 `false` 或删除；自动审查仍可保留。
- 全部停用：再把 `COSMOS_AUTO_REVIEW_ENABLED` 改为 `false` 或删除。
- 代码回滚：回滚 `.github/workflows/auto-review.yml` 和策略文件；已完成的 Git 合并不自动撤销，需要正常 revert PR。
- 禁止通过 `--admin`、扩大作者范围、接受 fork 或降低测试要求来“修复”失败的自动合并。
