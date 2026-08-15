# 只读探针阶段

PR4 增加了第一批可运行的 TCP/HTTP 探针，但仍然没有远程维修能力。探针的职责只有：发起一次受限观察、分类结果、输出统一的 `CheckResult`。

## 安全约束

- TCP 只连接明确配置的主机和端口，成功后立即关闭连接；
- HTTP 只允许 `http`/`https`，拒绝 URL 中的用户名、密码、query 和 fragment；
- HTTP 不读取响应 body，因此不会把订阅内容、Cookie 或页面凭据写进证据；
- 只记录状态码、延迟和错误分类，不记录完整 URL、异常字符串或原始响应；
- 每个探针单次执行、无重试；连续失败与恢复阈值由状态机负责；
- `degraded_latency_ms` 只产生 `degraded`，不会授权自动修复。

## 目标配置

`config/probes.example.json` 是无秘密示例。真实配置必须通过部署侧的 secret/reference 管理生成，不能直接把带 token 的订阅地址写进 JSON。对应结构见 `schemas/probe-target.schema.json`。

## 与后续控制面的关系

```text
ProbeConfig -> run_probe() -> CheckResult
                              |
                              v
                         apply_check()
                              |
              observe / repair / cooldown / notify
```

当前 PR 只实现箭头左侧和结果归一化。后续 Mac mini runner 负责按计划调度、持久化状态和生成证据；后续 VPS 适配器才会在人工审核过的白名单内消费 `repair` 动作。
