---
name: xian-research
description: >-
  研究《一念逍遥》的配置、战斗代码和授权抓包。默认从当前版本的表和 Lua 取证。
  伤害估算、会抗反解和刷怪草图是实验命令，不能当成已经证实的服务器规则。
  当用户要查技能、词条、秘境样本或版本里的战斗配置时使用。
---

# xian-research

默认路径是查当前客户端，不是先跑实验公式。

1. 用 `xian query`、`xian search`、`xian lua extract-fn` 找到表记录和函数。
2. 引用时写上渠道、版本、`表:主键:字段` 或 `文件:函数:行号`。
3. 只有用户要做数值估算时，才使用下面的实验命令。引用输出前先读 `experimental` 和 `evidence_class`。`D` 类结果不能写成游戏规则。

需要公式或样本口径时再读：
- [references/combat-formula-framework.md](references/combat-formula-framework.md)
- [references/affix-scope-verification.md](references/affix-scope-verification.md)
- [references/mijing-and-simulation-guide.md](references/mijing-and-simulation-guide.md)

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian research --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 取证

```text
xian research run --question "<原问题>" --catalog <索引目录> [--lua-root <源码目录>] --json
```

`run` 只收集候选表、样例行和代码片段，不回答机制对错。词条是否生效，要自己走完载体、affix 或 status、attrib、说明文本和 Lua。缺任何一步就写「当前无法判断」。

## 实验命令

这些命令的数字是估算。没有面板或样本时不要比较谁更强。

```text
xian research pvp --attack <攻击> --defense <防御> --tables <导表目录> --coefs <calc.lua.json> --skill-id <ID> --json
xian research mijing --jsonl <cap.jsonl> --tables <导表目录> --json
xian research sim-farm --monster-hp <气血> --dps <秒伤> --spawn-capacity <容量> --respawn-interval <秒> --json
```

- `pvp`：命中和会心系数在传入 `calc.lua.json` 时来自该表。二次曲线、30% 下限和分类连乘是假设，输出里 `quadratic_floor_and_multiplier_product` 为 `D`。
- `mijing`：分组、命中数、暴击数是计数。会抗和物攻是反解。传入导表目录时会读取其中的 `calc.lua.json`；没有这张表就用内置系数，并在 `crit_coefficients.source` 写明。镜像标记的记录会被拒绝。玩家标识默认掩码。
- `sim-farm`：只按参数做时间步。它不读刷怪表。

复杂估算用 `xian research init-script --name <专题名>` 写在研究目录里，不要把某次角色面板写进技能。

进程动态模块探测仅限在用户明确同意后运行 `xian runtime probe --yes [--pid <PID>]`；所有结论须按四级证据分层输出并保留可信度边界说明。
