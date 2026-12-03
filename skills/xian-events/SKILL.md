---
name: xian-events
description: >-
  解析《一念逍遥》活动、转盘、仙塔、商店与限时触发礼包配置，展开 reward_part* 外键奖励，区分必得/权重随机/自选并计算保底期望。
  当用户提到月活动、转盘探宝、礼包性价比、触发弹窗礼包、免费票核算或活动版本对比时使用。
---

# xian-events

动手前读 [references/event-lottery-and-giftpack-patterns.md](references/event-lottery-and-giftpack-patterns.md)。外键展开、`*_no_public` 和奖励分桶按当前导表核对。保底公式是数学模型，输出里的 `not_a_proven_server_rule` 为真时不要写成该活动的服务器规则。

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian events analyze --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 结构化活动与礼包分析流程

```text
xian events analyze --tables <导表目录> [--filter "<活动表正则>"] [--other <对比导表目录>] [--output <活动分析.md>] --json
```

1. **外键展开与期次隔离**：
   - `events analyze` 自动合并 `reward_part1..N.lua.json` 与 `item.lua.json` 展开字符串/整数奖励外键，并按期次（如 `activity_id`、轮次或 `YuanDan2027_*` 前缀）独立统计，绝不跨期混加历史活动数据。
   - 自动配对正式排期表与 `*_no_public`（证道服先行测试排期），报告中须写明各自起止时间窗。
2. **严格区分四类奖励语义**：
   - `fixed`（固定必得）、`weighted_random`（归一化权重概率与单抽期望）、`self_choose`（互斥自选箱，不求和）、`level_banded`（境界分段）。
   - 对未识别的自定义嵌套结构如实标记 `partial` / `unparsed` 并附原始片段，严禁输出空结果伪装为“无奖励”或将随机池当必得相加。
3. **限时触发礼包与凑档计算**：
   - 查询功法/古宝等限时弹窗礼包时，重点检查 `time_gift_pack`（`add_when_cost` 累计消耗触发阈值、`show_require_charge`）与 `dynamic_gift_pack`。
   - 复杂多层仙塔、不放回探宝或最低氪金礼包组合凑档，使用 `xian research init-script --name <活动名>` 在研究目录编写精确概率期望或动态规划脚本，客观列出免费票数、期望抽数、硬保底抽数与组合成本，不替用户做主观消费决断。
