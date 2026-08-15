# 受限自动修复 Gateway

状态机给出 `repair` 只代表“故障已经达到阈值，且本事件仍有一次自动修复预算”。它不是远程命令。PR6 增加的 gateway 负责把这个决定收敛成一个可审计的 `RepairRequest`，再选择性调用部署侧固定 wrapper。

## 硬门禁

1. 状态必须是 `repairing`，动作必须是唯一登记的 `restart_service`。
2. 事件必须提供 `backup_verified=true`；备份状态不明时拒绝执行。
3. `target` 与 `service` 必须在 `RepairRegistry` 中登记，且只允许安全 ID 字符集。
4. wrapper 路径必须是绝对路径；执行使用参数数组、`shell=False`、超时和非零退出分类。
5. 不把 stdout、stderr、异常文本或完整命令写入结果；只返回成功、退出码和错误分类。

## Wrapper 合同

部署到 VPS 的 wrapper 由人工安装和权限评审，gateway 只调用如下固定形态：

```text
<absolute-wrapper> --action restart_service --target <target> --service <service> --incident-id <incident>
```

wrapper 自身必须：

- 使用专用 maintenance 账户和最小 sudo 白名单；
- 只接受登记的服务和动作，拒绝交互 shell、端口转发、Firewall/SSH/协议/证书变更；
- 在动作前后写入脱敏审计记录并返回稳定退出码；
- 只重启单个已登记服务，不能升级、重装、删除或批量改客户端；
- 由外部探针和本地检查共同验证，失败进入冷却/升级，不自动连续重试。

当前 PR 只做计划与模拟执行测试，没有安装 wrapper，也没有触碰真实 VPS。
