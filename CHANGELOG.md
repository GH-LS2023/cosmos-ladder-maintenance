# Changelog

本项目从工程骨架直接进入面向无人值守运行的版本序列。每个大版本都保留独立提交、测试和迁移说明。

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
