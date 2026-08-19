# V6：受控交付与可验证发布

V6 版本号为 `6.0.0`，目标是让代码从通过测试到进入 `main`、再到生成可核验发布物形成完整证据链。

## 自动交付

自动审查和自动合并共用默认分支中的受信策略，但分别由 `COSMOS_AUTO_REVIEW_ENABLED=true` 和 `COSMOS_AUTO_MERGE_ENABLED=true` 控制。合并前会重新读取上游 run、PR 作者/来源/base/head/title/draft 和 review；最终命令固定为 `--squash --match-head-commit`，不允许 `--admin`。

首次上线属于 bootstrap：包含合并能力的 PR 自己不能依赖尚未进入 `main` 的新工作流完成自动合并。该 PR 应在现有自动审查通过后由维护者或受控 CLI 合并；之后另建无风险验证 PR，证明“测试 → 审批 → 合并 → main 更新”全链路。

## 标签发布

`.github/workflows/release.yml` 只接受 `v*` tag，并要求 tag、`pyproject.toml` 和 `ladderctl.version.__version__` 三者精确一致。发布 job 会：

1. 对标签指向的精确 commit 重跑全量测试；
2. 用 `git archive` 生成版本化源码 ZIP；
3. 生成 `SHA256SUMS`；
4. 始终生成包含版本、仓库、source SHA、归档 SHA-256 和 workflow run ID 的 `provenance.json`；
5. 用 `gh release create --verify-tag` 发布归档、provenance 和校验和；
6. 在支持私有仓库 attestation 的 GitHub Enterprise Cloud 计划中，可设置 `COSMOS_ATTESTATIONS_ENABLED=true`，再由固定 commit SHA 的官方 `actions/attest` 生成签名 provenance。

GitHub Free、Pro、Team 的私有仓库不支持 artifact attestation，因此默认关闭该可选步骤，不影响归档和 `provenance.json` 发布。发布验收不能只看 tag：还要检查 release assets、SHA-256、provenance、Actions run 的 commit SHA，以及 tag 是否可从预期 `main` 历史到达。

## 回滚

- 自动合并按 [auto-review.md](auto-review.md) 的变量顺序停用；不要删除审计记录。
- 错误 release 不覆盖同名资产：撤下 release、保留事件证据、用修复提交和新 patch 版本重新发布。
- tag 如果已经对外使用，不移动 tag 指针；创建新版本。
- 运行时代码回滚到 v5 时，v5 仍能读取 v4/v5 格式状态，但应先归档 v6 journal、outbox 和当前状态。
