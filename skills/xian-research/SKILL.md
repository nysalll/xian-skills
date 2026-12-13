---
name: xian-research
description: 研究《一念逍遥》神通研习、功法突破、词条生效、秘境效率与战斗机制。按当前账号比较跨节点收益，核对配置、客户端函数与已有实测。
---

# xian-research

先分辨玩家在问“怎么生效”还是“下一步怎么点”。前者先查规则；后者把当前档、下一档和能改变结果的临界点放在一起算。只追问会改变选择的条件。

有索引先跑 `xian research run --brief --catalog <索引> --question "<原问题>" --json`。已知内部键可加 `--term <键>`，多个键重复传。按 `evidence.terms` 分开判断，不能用一个字段的引用证明另一个字段也生效。先解决 `warnings` 中的版本、同名和分片问题。

- 只有定义、注释、默认值或历史脚本：只报发现位置，不下生效或废弃结论。
- 只有界面、请求、角色缓存或消息：说清显示了什么、读到什么。客户端收到伤害值，不能证明伤害怎么计算。
- `reference` 也只是候选。读调用方，确认本版入口可达、条件满足、结果实际被用，再解释客户端规则。缺任何一环时明确缺口；模型默认系数和历史报告不可补作实测。

## 按机制取证

- **神通研习**：从 `skill` 确认 ID、职业和 `type`。用 `xian research training --tables <目录> --skill-id <ID> --from-level <当前研习级> --to-level <目标研习级> --json`。在本版 `skill_mgr` 核对 `get_trainable_skill_attack_scale`、`calc_skill_attack` 和调用方。比较节点前、节点、节点后，列出各级心得和神通等级要求。检查状态变化；只在读法吻合时采用工具换算。仙界进阶是另一条线。
- **功法**：区分领悟、节点、层突破、整本加成和外围增幅。由 `inner_skill_bonus` 追到 `affix`、`attrib` 或专用计算分支。末层倍率具体乘的是哪个小计？取整在何处？分别试普通功法和活动功法。只计当前进度到目标档的新增消耗，把前置门槛另列。
- **增减伤**：分开触发者、实际造成伤害的技能、承受者和状态。查子技能与专属说明，寻找同分类例外。只看 `skill_classify_type` 无法排除额外加成。见 [词条](references/affix-scope-verification.md) 和 [战斗公式](references/combat-formula-framework.md)。
- **挂机**：先问地图与目标，区分击杀数、有效掉落和单位时间收益。对照刷新批次、出手顺序、冷却、目标数及溢伤。现有样本固定地图、时长和其他条件后再比。见 [秘境](references/mijing-and-simulation-guide.md)。

## 工具没有覆盖的情况

`xian research analyze --question "<问题>" --json` 给检索建议；`research run` 会写证据文件，结果只供定位。需要逐行统计时用 `research init-script --name <专题>` 建脚本，记录版本、样本数、缺失项、反例和复算方法。先用一个可手算案例验算法，再批量跑。结论与老报告冲突时先对照版本和输入。

实测可验证特定条件下的现象，不能凭配置推定服务端结算。`pvp`、`mijing`、`sim-farm` 的估算要说明适用条件。新采集或进程探测须说明影响并经明确同意才可加 `--yes`。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
