---
name: xian-events
description: 分析《一念逍遥》活动、商店、礼包、奖励、兑换成本与免费票数；区分固定收益和概率收益。
---

# xian-events

先确定渠道、活动期次、境界和目标。只算已有预算时直接算；需要配置时用 `xian events analyze --tables <导表目录> --filter "<活动表正则>" --json`，对比再加 `--other <另一份导表>`。

- 查 `reward_part*` 与道具表，分开必得、随机、自选和境界分段；不跨期相加。`partial` / `unparsed` 表示缺数据，不是零奖励。
- 判断“能不能领”时用 `xian research run --brief --catalog <索引> --question "<原问题>" --json` 查看 `evidence.warnings`。先确认当期入口引用奖励键，再核对个人资格和服务端开放状态。只有奖励定义就只报内容；收到剩余次数也不能推断重置规则。缺少状态时列条件，不承诺能领。
- 按目标列出缺口、免费次数、兑换上限和每种方案的消耗。区分个人剩余次数与配置上限。预算来自玩家提供的余额或其指定的 `xian player plan` 账本，不把假设消费写入账本。
- 遇到保底、弹窗礼包、`*_no_public` 或复杂奖池再读 [活动规则核对](references/event-lottery-and-giftpack-patterns.md)。从当期入口追到奖池选择、轮次、抽后状态和重置条件。保底阈值不能证明出了大奖以后重置；证据不足时分首次保底、循环保底分别算。模拟记录种子、次数与输出分布。预置配置不代表已开服。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
