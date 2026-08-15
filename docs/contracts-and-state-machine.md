# 健康检查契约与事件状态机

本 PR 把“检查结果如何变成事件和动作”固定成可测试的纯逻辑。它不连接 VPS、不执行 shell，也不接触密码；真正的执行器只能消费明确的 `repair` 动作，并继续经过修复白名单与备份校验。

## 结果契约

每次本地或外部检查输出一条 `CheckResult`，对应 [health-result.schema.json](../schemas/health-result.schema.json)：

- `status=up`：检查成功；
- `status=degraded`：可用但异常，记录观察，不授权自动修复；
- `status=down`：失败，进入连续失败计数；
- `error_class` 使用分类名，不写入凭证、完整 URL、命令行或原始响应；
- `evidence_ref` 只指向脱敏证据包中的相对路径。

事件对象遵循 [incident.schema.json](../schemas/incident.schema.json)，将目标、严重度、状态、证据引用和修复次数分开记录，便于 Mac mini 常驻执行器和 Codex 后续接手同一事件。

## 状态与动作

```mermaid
stateDiagram-v2
    [*] --> up
    up --> down_candidate: down
    down_candidate --> down_candidate: 未达到失败阈值/宽限期
    down_candidate --> repairing: 达到阈值且修复预算可用
    down_candidate --> up: up
    repairing --> down_confirmed: 冷却期内仍 down
    repairing --> recovered: 连续成功达到恢复阈值
    down_confirmed --> escalated: 修复预算耗尽
    down_confirmed --> repairing: 冷却结束且预算可用
    recovered --> up: 后续健康
    escalated --> escalated: 持续失败，不重复通知
    up --> up: degraded，仅观察
```

默认策略为连续 3 次失败、至少 120 秒宽限期后才允许一次自动修复；修复后 600 秒冷却，最多自动修复 1 次；恢复需要连续 2 次成功。正式配置由 `config/inventory.example.yaml` 继承并在部署侧覆盖。

状态机只输出以下动作：

- `observe`：记录，不改变服务；
- `repair`：交给后续白名单执行器；
- `cooldown`：不重试，进入通知路径；
- `recover`：记录恢复并通知一次；
- `notify`：需要用户介入。

## 运行要求

`src/ladderctl/state_machine.py` 的 `apply_check()` 是纯函数：相同的旧状态、结果和策略必须得到相同的转移。这样可以用事件日志重放事故，并在 Windows 开发机上验证后再部署到 Mac mini。当前测试使用 Python 标准库，不依赖 VPS、面板或第三方 SDK。
