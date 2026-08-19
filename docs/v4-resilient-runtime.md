# V4：可恢复运行时

V4 把一次性 cycle runner 升级为适合长期调度的可靠运行单元，版本号为 `4.0.0`。

## 运行保证

- 同一运行态文件只能由一个 cycle 持有独占租约；重叠的 systemd/launchd 调度会快速失败，不会并发重放状态机。
- 租约带唯一 token，正常退出只删除自己持有的锁；超过 `--stale-lock-seconds` 的遗留锁可以自动回收。
- 状态仍通过同目录临时文件和 `os.replace` 原子提交，并在替换前保存上一份通过严格解码的 `state.json.bak`。
- 主状态损坏时只接受通过同一契约校验的备份；主状态和备份都不可用时停止运行，不猜测状态。
- `--journal` 写入每轮脱敏 JSONL，追加后调用 `fsync`，供事故回放和调度健康检查使用。

## 推荐命令

```powershell
cosmos-ladder-runner `
  --config C:\ProgramData\cosmos-ladder\probes.json `
  --state C:\ProgramData\cosmos-ladder\runtime\state.json `
  --journal C:\ProgramData\cosmos-ladder\runtime\cycles.jsonl `
  --lock-timeout-seconds 0 `
  --stale-lock-seconds 900
```

运行态、备份、锁和 journal 必须放在 Git checkout 外。备份只用于恢复控制器的最小事件状态，不能替代生产配置与 restic 备份。
