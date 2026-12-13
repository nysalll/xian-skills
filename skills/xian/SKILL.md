---
name: xian
description: 用玩家本机数据研究《一念逍遥》。解释红点、按钮、面板和实测不一致的原因，查神通、功法、词条与活动机制，核对热更差异，结合账号比较养成选择。
---

# xian

玩家问“为什么”时，先把现象拆成能分别核对的条件。比如灵画亮红点却点不了，分别追红点标记、选中对象和确认时的材料检查。玩家问“值不值”时，再比较当前进度下的投入和收益。只追问会改变结论的账号信息。

## 先找到这次实际使用的数据

1. 有指定目录就从那里开始；否则用 `xian status --no-device --json` 查本地快照。确认渠道、版本、导表和源码是否对应。当前设备、上次同步和已有报告可能是三个版本。需要查表名再读 [系统映射](references/system-table-map.md)。
2. 用 `xian query --catalog <索引> --q "<游戏里的名字>" --json` 找实体，核对职业、技能 ID、获得途径或活动期次。同名表、数值相同、文件更新都只是线索。找不到时换用说明文案、内部属性键、主键引用或入口函数。
3. 追到实际读取处。区分配置定义、显示文案、按钮条件、红点条件、属性汇总与服务端结果。遇到旧表并存、字段缺失、同名多条、分片迁移，按 [核对步骤](references/workflow.md) 找反例。未找到读取处就说清证据停在哪里。
4. 回答时先说对这个号有什么影响，再给关键数字和可复查的位置。单个问题不用生成报告。需要批量验证时用独立脚本，检查全表例外并保留可复算的输入口径。

## 按问题选择工具

- “还差几级出效果、哪个节点值得点、这条加成给谁”：`xian-research`。神通研习可用 `xian research training --help`。
- “免费次数够不够、抽到后会不会重置”：`xian-events`。先找当期实际使用的奖池与状态。
- “数值没动为什么表现变了”：`xian-updates`。同时核对两版配置和读表代码。
- 安装和诊断 `xian-setup`，快照 `xian-client`，查表与函数 `xian-lua`，资源 `xian-assets`，授权记录 `xian-capture`。只有明确要求保存收支时才用 `xian player`。

启动器或参数异常见 [命令速查](references/cli-reference.md)。同步、下载外部工具、录制、进程探测、提权或清理缓存前，说明范围、影响和保存位置，等用户明确同意后才能加 `--yes`。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
