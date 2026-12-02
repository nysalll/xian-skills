---
name: xian-research
description: >-
  研究《一念逍遥》秘境怪物会抗、PVP 命中会心换算、神通、功法与伤害机制，严格区分客户端系数、实战样本与服务器未知结算。
  当用户要分析战斗机制、秘境反推、神通功法或切磋数值时使用。
---

# xian-research

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian research --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 研究顺序

不要只返回同名配置就结束，按以下顺序推进：

1. `xian status --json`
2. `xian research run --question "<原问题>" --catalog <索引> --channel official`
3. 组合五类查询定位完整配置链路与客户端函数：
   - 中文名称：`xian query --catalog <索引> --q "<名称>" --json`
   - 字段分布：`xian query --index <索引> --kind field --q <英文字段名> --json`
   - 英文 key / 源码定义：`xian search --root <导表或源码目录> --q <英文key> --json`
   - 跨表 ID 引用追踪：`xian query --link <ID> --tables-dir <导表目录> --link-mode all --json`（严格区分 `semantic_reference` 明确引用与 `value_match` 候选数值匹配）
   - 单表条件筛选：`xian query --table <表.json> --field <字段> --op <操作符> --value <值> --json`
   - 若目标表标记为 `data_status: "runtime_generated"`（顶层 `entries=0`），继续检索对应的 `*_partN.lua.json` 分片表或反编译 `.lua` 源码，严禁执行未受信任的游戏 Lua 代码。
4. 有用户授权的本地 `jsonl` 时运行 `xian research mijing --jsonl <文件> --me <角色标识> --json`。
5. 用 `xian research pvp` 做客户端公式换算，并在结论中保留 `limitation`（客户端系数不等于服务器最终结算）。
6. 需要编写专项验算时运行 `xian research init-script --name <题目>`，脚本与结果放在研究目录的 `outputs/`，不要把单次角色面板写进仓库。

```text
xian research pvp --hitrate 500000 --dodge 400000 --crit 900000 --crit-resist 700000 --json
xian research mijing --jsonl <cap.jsonl> --json
```

动态探测须在用户明确同意后才能运行 `xian runtime probe --yes [--pid <PID>]`（仅列出进程与模块名，不调用游戏函数）；结论按“已确认事实、有证据支持的推断、待验证假设、当前无法判断”四节输出。
