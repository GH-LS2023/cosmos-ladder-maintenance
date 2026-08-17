# PR 自动审查记录

本仓库的目标是让自动化开发 PR 能够留下真实的 GitHub `APPROVED` 审查记录，同时不让自动化流程直接合并 `main`。

## 工作方式

```text
tests 成功
    ↓ workflow_run
从 main 读取受信任策略
    ↓ 精确匹配测试提交 SHA
检查作者、来源仓库、分支前缀、标题前缀、draft 状态
    ↓ 全部满足
GitHub Actions App 提交 APPROVE
    ↓
合并仍然由人工或另外的显式发布流程完成
```

工作流文件是 `.github/workflows/auto-review.yml`，策略文件是
`config/auto-review-policy.json`。工作流使用 `workflow_run`，任务会先启动并在
日志中记录上游事件、测试结论和启用开关的跳过原因，再决定是否继续；从默认分支
读取策略，不 checkout 或执行 PR 分支代码。这是为了避免把有写权限的 token 暴露给
不受信任的 PR 内容，同时保留可审计的门禁证据。

## 一次性启用

默认关闭。要启用真实的自动批准，需要仓库维护者完成以下配置：

1. 先将本工作流合并到 `main`。
2. 在 GitHub `Settings → Actions → General → Workflow permissions` 中启用
   **Allow GitHub Actions to create and approve pull requests**。
3. 在仓库 `Settings → Secrets and variables → Actions → Variables` 新建：
   `COSMOS_AUTO_REVIEW_ENABLED=true`。

GitHub 官方说明：
<https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository>

这里使用的是仓库的 `GITHUB_TOKEN`，它代表 GitHub Actions App，而不是
`GH-LS2023` 作者账号，因此不依赖作者批准自己的 PR。若仓库设置没有允许
Actions 批准 PR，工作流会在提交 review 时失败，而不会降级为伪造 COMMENT。

## 自动批准的硬门槛

只有以下条件全部满足时才会提交 `APPROVE`：

- `tests` 工作流针对该 PR 的精确提交 SHA 成功；
- PR 作者为 `GH-LS2023`；
- PR 来自本仓库，不接受 fork head；
- base 为 `main`；
- head 分支以 `agent/` 开头；
- PR 标题以 `[auto-review]` 开头；
- PR 不是 draft。

任何条件不满足时，工作流只记录跳过，不提交审查。

## 验证 PR 约定

验证自动审批链时，从最新 `main` 创建一个 `agent/` 分支，使用
`[auto-review]` 标题前缀，并保持 PR 为非 draft。先等待 `tests` 成功，再检查
该 PR 的 Reviews 页面是否出现 GitHub Actions App 提交的 `APPROVED`；不能把
作者账号留下的 `COMMENT` 当作自动审批证据。

本次验证只补充这份记录，不修改运行时代码或部署配置；验证 PR 保持 open，作为
自动审批链的长期审计样本。

验证前已复核仓库变量 `COSMOS_AUTO_REVIEW_ENABLED` 的值为 `true`。

## 停用与回滚

- 将仓库变量 `COSMOS_AUTO_REVIEW_ENABLED` 改为 `false` 或删除即可停用；
- 删除或回滚 `.github/workflows/auto-review.yml` 即可移除流程；
- 该流程从不执行 merge、SSH、shell 维修、配置修改或生产部署；
- 当前 PR #9 不会被本流程追溯批准；流程进入 `main` 后，只对后续符合条件的 PR 生效。
