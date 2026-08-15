# Windows 开发机与 Mac mini 安装方式

项目通过 `pyproject.toml` 生成唯一的 `cosmos-ladder-runner` CLI。当前运行时只依赖 Python 标准库，避免在 Mac mini 上部署一套不可控的第三方 agent。

## 安装原则

- Windows：开发目录中用 `PYTHONPATH=src` 跑测试，也可以在开发 venv 中执行 `python -m pip install --no-deps .`；
- Mac mini：在 checkout 外建立专用 venv，checkout 固定到已验证 Git commit 后执行 `python -m pip install --no-deps .`；
- launchd 只调用 venv 内生成的 `cosmos-ladder-runner`，不调用系统 Python；
- 配置、运行态、日志、证据和备份仍然放在 checkout 外；
- 升级 package 前先在 Windows 验证、生成 PR、通过 stacked PR 审查，再在 Mac mini 留存旧 venv 以便回滚。

示例命令（路径和 commit 仅作占位）：

```text
python3.11 -m venv /Users/CHANGE_ME/cosmos-ladder-maintenance/venv
/Users/CHANGE_ME/cosmos-ladder-maintenance/venv/bin/python -m pip install --no-deps .
/Users/CHANGE_ME/cosmos-ladder-maintenance/venv/bin/cosmos-ladder-runner \
  --config /Users/CHANGE_ME/Library/Application Support/CosmosLadder/config/probes.json \
  --state /Users/CHANGE_ME/Library/Application Support/CosmosLadder/runtime/state.json
```

生产安装命令不得把 token、密码或完整订阅 URL 放入参数；真实配置通过受控文件权限和 secret reference 生成。
