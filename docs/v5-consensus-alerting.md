# V5：多视角共识与静默告警

V5 把探针结果与服务决策分成两层，版本号为 `5.0.0`。单个探针失败不再直接推动服务进入维修状态；只有达到共识门槛的服务评估才交给状态机。

## 共识模型

每个 probe 可声明：

- `service`：多个探针共同评估的服务 ID；
- `vantage`：`local`、`external` 或 `control`；
- 原有 `kind`、endpoint 和 timeout 仍只描述只读检查。

启用 `--consensus` 后，默认需要至少两个 `down` 来源，且至少一个来源标记为 `external`。未达到门槛但存在失败时，服务评估为 `degraded/failure_consensus_pending`，因此不能触发自动修复。

```powershell
cosmos-ladder-runner `
  --config C:\ProgramData\cosmos-ladder\probes.json `
  --state C:\ProgramData\cosmos-ladder\runtime\state.json `
  --journal C:\ProgramData\cosmos-ladder\runtime\cycles.jsonl `
  --notification-outbox C:\ProgramData\cosmos-ladder\runtime\notifications.jsonl `
  --consensus `
  --consensus-min-sources 2 `
  --consensus-min-external 1
```

`vantage` 是受信任的部署元数据，不是代码自动证明的网络位置。生产启用前，必须用独立运行位置或受控采集链确认 external 来源确实位于 VPS 故障域之外；同一主机上的两个 endpoint 只能算多信号，不能伪装成两个独立故障域。

## 通知 outbox

状态机现在为新故障生成稳定的无秘密 `INC-...` 标识。只有 transition 明确设置 `notify=true` 时才生成通知：冷却期再次失败、维修预算耗尽升级和确认恢复。健康 probe、候选失败和普通观察不通知。

通知先写本地 JSONL outbox，不在核心进程中持有 webhook URL 或 token。事件 ID 由 incident、目标、状态和原因确定，同一事件边只写一次。后续 delivery adapter 只能读取该脱敏 outbox，并在独立秘密边界中配置飞书或其他渠道。

## 迁移

- 不传 `--consensus` 时保持 v4 的逐探针状态行为。
- 启用共识后，运行态 key 从 probe ID 变为 service ID；第一次运行会以新服务状态开始，旧 probe 状态不会参与新决策。
- 建议先归档 v4 状态和 journal，在只读环境验证 service 分组与 external 来源，再启用新的运行态文件。
