---
name: xian-capture
description: 仅在玩家明确要求处理本人有权使用的《一念逍遥》本地会话记录时使用，优先返回脱敏统计。
---

# xian-capture

优先使用玩家指定的已有资料。只看汇总、必要字段与样本范围，说明计数口径和局限。涉及记录格式时查 [本地记录参考](references/zm-protocol-and-combat-messages.md)。

检查环境不等于同意采集。新录制涉及设备权限变更和敏感数据，先说明范围、影响、时长、保存位置及停止方式，必须获得明确同意才可加 `--yes`。不得自行提权、索取凭据或扩大采集范围。

不要把原始文件、会话标识、账号信息或其他玩家标识发送给云端模型、写进报告或提交到仓库。返回前检查脱敏结果。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
