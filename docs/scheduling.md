# 调度与忙循环防护

本项目的 cycle runner 是 one-shot：完成一轮探针、写入运行态后退出。调度器负责下一轮唤醒，不能把 one-shot 误配置成“退出即立即重启”。

## Mac mini

- `RunAtLoad=true`：主机或用户级 launchd 任务加载后先执行一轮；
- `StartInterval=60`：每 60 秒唤醒一轮；
- `ThrottleInterval=30`：即使运行异常，也限制短时间重复启动；
- 不设置 `KeepAlive=true`：否则 one-shot 正常退出也会被立即拉起，形成探测风暴；
- 通过独立 heartbeat 监控控制面是否仍按周期运行，不能只依赖 launchd 自身。

## VPS

systemd 使用 oneshot service + timer。timer 负责 `OnUnitActiveSec` 周期，`RandomizedDelaySec` 避免固定时间冲击；service 不设置 `Restart=always`，失败交给控制面事件和通知处理。

## 验证项

部署前至少观察 24 小时：实际周期、单轮耗时、状态文件更新时间、错误退出次数、heartbeat 延迟和日志增长量。发现短周期重复启动时，先停用自动维修，再修正调度配置。
