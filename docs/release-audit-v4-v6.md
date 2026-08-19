# V4–V6 发布与验证审计

审计日期：2026-08-19

## 三个大版本

| 版本 | 里程碑提交 | 核心边界 | 该阶段本地测试 |
| --- | --- | --- | --- |
| v4.0.0 | `34c06c2` | cycle 独占租约、已验证状态备份恢复、脱敏持久 journal | 41/41 |
| v5.0.0 | `7635f14` | service 多视角共识、稳定 incident ID、幂等通知 outbox | 48/48 |
| v6.0.0 | `dce848d` | SHA 绑定的受控 squash merge、版本发布契约、固定 Action 依赖 | 53/53 |

三个里程碑提交保留在 `agent/v4-v6-platform-upgrade` 分支。PR #14 按仓库策略 squash 进入 `main`，因此集成提交为 `11226b89538feabcd5cfe400ff46987eba2f6694`，其最终文件树与 v6 里程碑提交一致。

## PR #14 bootstrap 证据

- PR：<https://github.com/GH-LS2023/cosmos-ladder-maintenance/pull/14>
- 最终 head：`dce848db065f559a9133afaa9b6b5b2d440abae5`
- `tests` run：`32263889615`，结论 `success`
- 自动审查：`github-actions` 对最终 head 提交真实 `APPROVED`
- bootstrap squash merge：`11226b89538feabcd5cfe400ff46987eba2f6694`
- 刷新远端后，旧 `main` 是新 `origin/main` 的祖先，且升级分支最终 tree 与新 `origin/main` 无差异

之所以把这次合并标记为 bootstrap，是因为 PR #14 中的新自动合并代码在进入默认分支前不能执行自身。后续必须使用独立低风险 PR 验证真实自动合并。

## v6.0.0 Release 证据

- Tag：`v6.0.0`，指向并可从 `main` 到达的提交 `11226b89538feabcd5cfe400ff46987eba2f6694`
- Release：<https://github.com/GH-LS2023/cosmos-ladder-maintenance/releases/tag/v6.0.0>
- Release workflow run：`32264189492`，结论 `success`
- `cosmos-ladder-maintenance-6.0.0.zip`：`sha256:56e969e3f922f271ad926b29ff456444a61d1115de7402fc0544ad0d4ca38861`
- `provenance.json`：`sha256:e756f710e039f243cfa8da3f61b21efff61a5571c50b636e22dd69d2bdda87a8`
- 下载后按 `SHA256SUMS` 离线复核通过；provenance 中 `version=6.0.0`、source SHA 和 workflow run ID 均与远端一致

当前仓库为私有仓库，官方 artifact attestation 受 GitHub 套餐限制，默认关闭；无论该可选能力是否启用，Release 都会生成和发布可离线复核的 provenance 与校验和。

## 自动合并 E2E 验收合同

本文件所在的纯文档 PR 是新自动合并链的第一条 E2E 样本。验收必须同时证明：

1. `COSMOS_AUTO_REVIEW_ENABLED=true` 与 `COSMOS_AUTO_MERGE_ENABLED=true`；
2. `tests` 针对该 PR 的最终 head SHA 成功；
3. `github-actions` 对同一 SHA 提交 `APPROVED`；
4. `auto-review` 二次复核上游 run、作者、同仓来源、base/head、标题、draft、review 和 SHA；
5. 工作流以 squash + `--match-head-commit` 合并，不使用 `--admin`；
6. PR API 返回 `merged=true`，且 merge commit 可从刷新后的 `origin/main` 到达；
7. `origin/main` 的最终测试再次通过。

只满足其中一部分不能宣称自动合并闭环已经验证。

## 回滚

- 紧急停合并只需删除 `COSMOS_AUTO_MERGE_ENABLED` 或改为非 `true`；自动审查可继续运行。
- 停用审批再删除或关闭 `COSMOS_AUTO_REVIEW_ENABLED`。
- 已发布 tag 不移动；发现问题时用 revert PR 和新的 patch 版本修复。
- 生产自动修复仍受备份恢复、外部来源独立性、只读观察期和人工高风险门禁约束，本次发布未绕过这些条件。
