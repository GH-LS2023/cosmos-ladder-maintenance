# Mac mini 调度模板

`com.cosmos.ladder.maintenance.plist.example` 面向 PR5 的 one-shot cycle runner：机器启动时执行一次，之后每 60 秒执行一轮。它故意使用 `StartInterval`，不使用 `KeepAlive`；如果 runner 自身退出，launchd 不会把退出变成无限高速重启。

部署前必须：

1. 把 `CHANGE_ME` 替换成专用服务账户目录；
2. 在独立 venv 中安装固定 Git 提交，再把 `ProgramArguments` 指向生成的 `venv/bin/cosmos-ladder-runner`；
3. 将 config、runtime state、日志、evidence 和 backup 放在 checkout 外；
4. 先以只读模式运行并观察 heartbeat、调度间隔和状态文件原子替换；
5. 只有在故障注入与熔断演练通过后，才允许让 runner 产生 repair request。

不要在 plist 中写入 SSH key、webhook、订阅、token 或任何真实服务器地址。
