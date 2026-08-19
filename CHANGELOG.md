# Changelog

本项目从工程骨架直接进入面向无人值守运行的版本序列。每个大版本都保留独立提交、测试和迁移说明。

## 6.0.0 - 2026-08-19

- 自动审查链增加独立自动合并开关，并在合并前复核上游 run、PR 全部信任字段、审批和精确 head SHA。
- 自动合并固定 squash + `--match-head-commit`，禁止 `--admin`，合并后复核 `merged` 与 merge commit。
- 增加 tag/元数据/运行时版本三方一致的发布契约、源码归档、SHA-256、provenance 清单、可选官方 attestation 与 GitHub Release。
- GitHub 官方 Actions 固定到经官方仓库解析的完整 commit SHA。
- CLI 增加 `--version`，新增根级安全报告策略和 bootstrap/回滚文档。

## 5.0.0 - 2026-08-19

- 增加按 service 聚合的 local/external/control 多视角健康共识。
- 默认要求两个失败来源且至少一个 external，单来源失败只会降级，不能授权维修。
- 状态机为每次故障生成稳定 incident ID，并在恢复后只通知一次再归一为健康。
- 增加脱敏、幂等的通知 JSONL outbox；核心进程不持有 webhook 凭据。
- probe 配置和 JSON Schema 增加 `service`、`vantage`，新增通知事件 Schema。

## 4.0.0 - 2026-08-19

- 增加跨平台 cycle 独占租约、超时和遗留锁回收。
- 保留上一份严格校验的运行态备份，主状态损坏时可验证恢复。
- 增加脱敏、追加式且落盘同步的 JSONL cycle journal。
- CLI 增加 journal、锁等待和遗留锁阈值参数。
