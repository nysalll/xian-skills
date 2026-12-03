---
name: xian-research
description: >-
  研究《一念逍遥》秘境科学反推、刷怪效率模拟、PVP 完整伤害流水线、神通倍率组装与词条生效证明，严格区分客户端模型与服务端结算。
  当用户要分析战斗公式、词条生效范围、秘境怪物数值、神通功法或培养边际收益时使用。
---

# xian-research

动手前按问题类型阅读对应领域手册：
- 战斗公式、12 独立乘区与神通倍率组装：[references/combat-formula-framework.md](references/combat-formula-framework.md)
- 词条/属性生效四步证明链与边际价值折算：[references/affix-scope-verification.md](references/affix-scope-verification.md)
- 秘境抓包科学反推口径与刷怪模拟：[references/mijing-and-simulation-guide.md](references/mijing-and-simulation-guide.md)

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian research --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 开放式深度研究规程

1. **证据包与配置溯源**：
   - 运行 `xian research run --question "<原问题>" --catalog <索引目录> [--lua-root <源码目录>] --json` 自动检索高相关配置表、采样记录、跨表语义引用与代码片段，生成 `evidence_bundle.json`。
   - 回答“某词条对小世界/仙术/灵兽生不生效”时，必须走完 **`载体表 -> affix/status -> attrib (entity_group/分类) -> helper_tip + Lua 源码 (extract-fn)`** 四步闭合证明链，绝不凭中文名猜测。
2. **PVP 伤害流水线、神通倍率组装与边际对比**：
   ```text
   xian research pvp --attack 8000000 --defense 5000000 --hitrate 600000 --dodge 400000 --crit 1200000 --crit-resist 800000 --my-dim 200 --op-dim 100 --dmg-bonus 140 --op-dmg-reduce 120 --tables <导表目录> --skill-id 5119 --skill-level 80 --addition-rank 2 --user-rank 17 --json
   ```
   - 比较两种培养方案（如“加穿甲 vs 加增伤”、“古宝升星 vs 注灵”）时，代入相同基准面板分别计算 `expected_damage_per_cast` 与单位成本边际提升率，不要用虚战评分表 `capacity_calc` 替代实战收益。
3. **秘境抓包科学反推与刷怪离散模拟**：
   ```text
   xian research mijing --jsonl <cap.jsonl或目录> [--tables <导表目录>] --json
   xian research sim-farm --monster-hp 273833445 --dps 120000000 --aoe-targets 4 --spawn-capacity 6 --respawn-interval 5 --json
   ```
   - `mijing` 按 `(秘境, 怪物名, class_id, 气血档)` 分组。加载了技能表时只统计 `shentong`，并默认跳过 `4700`/`5900`（这条跳过规则要在报告里写明版本边界）。会抗和物攻是统计反解，不是服务端面板。带切磋镜像标记的记录会被拒绝。玩家 RID 默认掩码。输出里的 `credibility` 写了哪些数是计数、哪些是模型。
4. **自定义验算脚本**：复杂机制模拟统一运行 `xian research init-script --name <专题名>`，在研究目录 `outputs/` 内编写可复现脚本，严禁将个人角色面板或特定版本答案硬编码进公共技能。

进程动态模块探测仅限在用户明确同意后运行 `xian runtime probe --yes [--pid <PID>]`；所有结论须按四级证据分层输出并保留可信度边界说明。
