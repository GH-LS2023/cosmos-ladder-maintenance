# 只读 Cycle Runner 与 Mac mini 接入契约

PR5 把“定时检查一轮”编排成可运行单元：加载无秘密 JSON 探针配置，执行每个探针，调用事件状态机，并把下一轮所需的最小状态原子写入运行态文件。

## 一轮执行

```text
probe JSON -> strict loader -> one TCP/HTTP probe
                                  |
                                  v
                            CheckResult
                                  |
                                  v
                         apply_check(state, result)
                                  |
          observations + transitions + next runtime state
```

`python -m ladderctl --config <probe-json> --state <runtime-json>` 只执行一轮，输出脱敏后的 JSON 结果。`StateStore` 用临时文件加 `os.replace` 原子替换运行态，避免进程中断留下半个 JSON。

## 常驻部署约束

- Mac mini 的 launchd 只负责按计划拉起 runner；runner 失败由 launchd 重启，但异常频率由后续 heartbeat/熔断逻辑监控；
- `--state` 必须位于 Git checkout 外的专用运行目录，不能写进仓库；
- runner 输出可发送给 Codex 的内容经过 `redact_data()`，不会把探针细节中的敏感字段直接打印出去；
- cycle runner 看到 `repair` 只记录决策，绝不执行重启、SSH、shell、面板或防火墙动作；
- 未来维修执行器必须是单独 PR、单独白名单和单独故障注入门禁。

## 失败策略

- 配置错误：启动失败，通知配置维护者，不尝试维修；
- 单个探针内部异常：转成 `degraded/probe_internal_error`，不推动 down 计数；
- 状态文件损坏：拒绝猜测旧状态，停止本轮并通知；
- 状态文件写入失败：本轮结果不应被视为已持久化，必须通知控制面异常。
