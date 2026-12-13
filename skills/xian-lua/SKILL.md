---
name: xian-lua
description: 查询《一念逍遥》道具、技能、配置字段和客户端逻辑，或用已有快照构建本地索引。
---

# xian-lua

先用已有索引，核对渠道和版本。只读取回答所需的行，优先 `--json`：

- 中文名：`xian query --catalog <索引目录> --q "<关键词>"`。记录 ID 再用 `xian query --link <ID> --tables-dir <导表目录> --link-mode semantic`。数值相同不证明存在引用。
- 字段或函数：`xian query --index <索引目录> --kind field --q <字段>`。查函数把 `field` 换成 `func`，再用 `xian lua extract-fn --file <文件> --func <函数>` 核对。
- `runtime_generated` 或空表先查同组 `*_partN`，不能把未导出的数据当零，不执行游戏 Lua。
- 缺索引才考虑 `xian lua build --channel <渠道> --snapshot <ID>`，覆盖 Lua64 和 Lua32 独有分片。先核对快照和磁盘空间；下载外部工具或同步数据须经明确同意才加 `--yes`。

分片、构建失败或字节码检索再读 [构建与查询](references/lua-pipeline-and-probes.md)。答复注明版本、记录与关键字段，不把展示逻辑说成服务器规则。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
