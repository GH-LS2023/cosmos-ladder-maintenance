# 跨平台部署骨架

部署分为“开发机验证、控制面常驻、目标机受限执行”三层。模板只给出进程托管和目录边界，不携带真实用户、主机、密钥或 webhook。

## Windows 开发机

- 只运行单元测试、契约测试、模拟探针和脱敏器；
- 不作为 24×7 控制面，不在任务计划程序中保存生产凭据；
- 任何本地证据先进入被 `.gitignore` 保护的 `evidence/inbox/`，通过脱敏后才可复制到共享目录；
- 推送前必须执行测试、`git diff --check` 和候选文件 secret scan。

## Mac mini 控制面

- 使用 `launchd` 按 `RunAtLoad + StartInterval` 调度单轮 runner，模板见 `deploy/mac-mini/`；
- runner、配置、运行态、日志、证据和备份分置于独立目录，均不放在 Git checkout 内；
- one-shot runner 不使用 `KeepAlive`，避免“执行一轮即退出”与常驻拉起组合成忙循环；重复失败由 runner 自己熔断并发出通知；
- 生产密钥通过 macOS Keychain 或受控环境注入，禁止写入 plist、YAML、日志和进程参数；
- Mac mini 自身必须有外部 heartbeat，避免“控制面本身挂了却没有告警”。

## VPS 目标机

- 使用专用 `maintenance` 账户和受限 SSH wrapper；模板见 `deploy/vps/`；
- wrapper 只暴露登记过的动作，例如单一服务重启和状态读取，拒绝交互式 shell、端口转发、任意命令、Firewall/SSH 修改；
- systemd 任务以最小权限运行，运行目录使用 `ProtectSystem`、`ProtectHome`、`NoNewPrivileges` 等隔离项；
- 自动维修前必须先做可验证备份，动作后由外部探针和本地检查共同确认；
- 升级、重装、证书/密钥/协议变更不进入自动 Runbook。

## 发布门禁

1. Windows 本地测试和脱敏测试通过。
2. 在临时目录验证配置、状态重放、备份 manifest 和恢复流程。
3. Mac mini 先以只读模式运行 7 天，确认调度、心跳和事件去重。
4. VPS 只启用只读检查，再灰度一个低风险重启 Runbook。
5. 故障注入、冷却、熔断和恢复演练完成后，才允许进入生产自动修复。
