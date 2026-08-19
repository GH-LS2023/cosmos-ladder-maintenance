# cosmos-ladder-maintenance

公司自托管代理服务的长期维护工程。

本仓库只保存可审计的代码、策略、Runbook、部署模板和脱敏文档，不保存真实密码、订阅链接、UUID、私钥、二维码、原始日志或生产数据库。

## 目标

- Windows 本机完成开发、测试和模拟故障；
- Mac mini 作为 24×7 维护控制面，负责探针、事件状态、告警、备份和受限维修；
- VPS 继续承载实际的 Xray/3x-ui 服务；
- Codex 在收到事件证据后协助诊断和执行允许的 Runbook；
- 正常时静默运行，只有需要人工决策时才通知。

## 当前阶段

当前稳定开发版本为 **6.0.0**。运行面已具备可恢复 cycle、多视角故障共识和幂等通知 outbox；交付面已具备受控自动合并、版本一致性校验、归档校验和与 provenance 发布契约。在外部来源独立性、生产备份恢复演练和只读观察完成前，仍不启用生产自动修复。版本演进见 [CHANGELOG.md](CHANGELOG.md)。

## 目录约定

```text
src/                 核心 CLI 与平台适配器
schemas/             JSON 数据契约
policies/            阈值、状态机和修复策略
runbooks/            可审计的受限修复流程
deploy/              macOS launchd、Linux systemd 和权限模板
tests/               单元测试、模拟器和故障演练
docs/                架构、实施计划和安全边界
evidence/            本地事件证据；默认不进入 Git
```

## 安全规则

1. 生产秘密只能通过外部秘密存储或运行环境注入；
2. 不执行来源不明的一键安装脚本；
3. 模型不能直接获得任意 root Shell；
4. 任何修复都必须先采集证据、备份、单次变更和验证；
5. 涉及 SSH、Firewall、密钥、协议秘密、客户端批量变更或疑似入侵时必须停在人工门禁。

## 开发入口

运行时可靠性见 [docs/v4-resilient-runtime.md](docs/v4-resilient-runtime.md)，多视角共识与静默告警见 [docs/v5-consensus-alerting.md](docs/v5-consensus-alerting.md)，交付与发布见 [docs/v6-delivery-release.md](docs/v6-delivery-release.md)。当前工作区中已有的历史手册、诊断脚本和管理文件均按本地遗留资料处理，尚未发布到仓库。

## PR 自动审查

自动化 PR 的审批与受控合并门槛见 [docs/auto-review.md](docs/auto-review.md)。审查和合并默认分别关闭；只有通过测试、来自本仓库 `agent/` 分支且显式使用 `[auto-review]` 标题前缀的 PR 才可进入审批，合并还会二次复核同一 head SHA 并固定使用 squash。
