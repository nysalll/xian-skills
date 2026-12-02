---
name: xian-events
description: >-
  从《一念逍遥》配置表中识别活动、礼包、商店与兑换表，汇总确定奖励和资源消耗，并对比不同版本的活动变化。
  当用户提到活动、月活动、礼包、奖励、兑换消耗或活动差异时使用。
---

# xian-events

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian events analyze --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 活动分析流程

```text
xian events analyze --tables <导表目录> [--other <另一套导表>] [--output <活动.md>] --json
```

- 按表名和字段识别活动、商店、任务、奖励与兑换配置。
- 配置中明确写出的固定数量直接加总，并在配置含名称时附带道具名。
- 概率掉落、保底、个人实时限购与服务器动态条件必须单独列为“待验证假设”或“当前无法判断”，不得混同为确定可得数量。
- 传入 `--other` 对比两套导表时，分别说明新增、删除和内容变化。
- 若尚未导表，提示用户先通过 `xian lua tables` 导出配置 JSON，绝不编造活动奖励。
