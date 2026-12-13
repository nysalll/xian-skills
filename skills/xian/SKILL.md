---
name: xian
description: 用玩家本机数据研究《一念逍遥》。解释红点、按钮、面板和实测不一致的原因，查神通、功法、词条与活动机制，核对热更差异，结合账号比较养成选择。
---

# xian

玩家问“为什么”时，先把现象拆成能分别核对的条件。比如灵画亮红点却点不了，分别追红点标记、选中对象和确认时的材料检查。玩家问“值不值”时，再比较当前进度下的投入和收益。只追问会改变结论的账号信息。

## 先核对证据，再回答机制问题

1. 有指定目录就从那里开始；否则用 `xian status --no-device --json` 找快照。核对渠道、版本和期次。来源冲突先停，不能拿另一版补空白。
2. 查名字用 `xian query --catalog <索引> --q "<名字>" --json`。问“是否生效、怎么算、有没有废弃”时，有索引先跑 `xian research run --brief --catalog <索引> --question "<原问题>" --json`。先看 `evidence.summary` 和 `warnings`，再逐项核对 `terms` 和 `consumer_candidates`。无索引或命令失败时，只用实际读到的证据。
3. `insufficient`：说缺什么；`config_only`：只报表值；`indirect_only`：只解释对应的显示、请求或状态；`client_candidate`：读完整函数，追到当前入口、判断条件和输出对象，找一个反例。**以上都不代表已生效。** 检索不到不能判废弃；收到结果不能反推出服务端算法。
4. 回答先说能确认的影响，附版本和表键或函数位置；推测另说。不能判断时指出一个能区分两种解释的条件，不编造数值或最优方案。单个问题不生成报告。遇到同名、旧表或动态字段，读[核对步骤](references/workflow.md)；[系统映射](references/system-table-map.md)只供找入口。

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
