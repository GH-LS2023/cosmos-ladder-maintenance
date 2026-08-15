# 部署模板

这里的文件是模板，不是可直接用于生产的安装脚本。部署前必须替换 `CHANGE_ME` 路径、建立专用账户、登记 Runbook，并通过配置/权限评审。

- `mac-mini/`：24×7 控制面 `launchd` 模板；
- `vps/`：VPS 健康检查 `systemd` service/timer 模板；
- Windows 开发机不部署常驻服务，参见 [跨平台部署骨架](../docs/deployment.md)。

模板中不包含真实 SSH 主机、用户名、密钥、订阅、token 或 webhook。
