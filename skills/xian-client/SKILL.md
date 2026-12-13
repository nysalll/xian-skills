---
name: xian-client
description: 识别《一念逍遥》正式服、证道服版本；按玩家要求导入、同步或核对本机客户端快照。
---

# xian-client

- 只问设备版本用 `xian client version --json`。本机历史用 `xian client snapshots --channel <渠道> --json`。正式服 `official`，证道服 `zhengdao`。本机快照不一定是当前线上版本。
- 优先用已有快照。`xian client inspect --channel <渠道> --snapshot <ID> --json` 核对渠道、版本、`apk_base` 和 `hotfix`。热更覆盖同名底包文件；缺一侧时不要据此判断某配置已删除。
- 玩家提供本地文件时用 `xian client import-dir --channel <渠道> --src <files目录> --apk <APK>`。从设备同步须先说明渠道、文件范围、占用空间和保存位置；明确同意后才用 `xian client sync --channel <渠道> --yes`。多设备先选定 `--device`。
- 查看版本或核验快照不需要 `--yes`。同步后核对返回的快照 ID，再交给 `xian-lua` 或 `xian-updates`。除非外部工具需要，不展开整个目录。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
