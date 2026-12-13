---
name: xian-lua
description: 查询《一念逍遥》道具、技能、配置字段和客户端逻辑，或用已有快照构建本地索引。
---

# xian-lua

先用已有索引，核对渠道和版本。只读取回答所需的行，优先 `--json`：

- 中文名：`xian query --catalog <索引目录> --q "<关键词>"`。先看 `warnings`；同名要核对主键、职业和期次。`id_kind=position` 是数组下标。`xian query --link <ID> --catalog <索引目录> --link-mode semantic` 只按字段猜关联，`primary_key` 是定义本身。
- 判断是否生效：`xian research run --brief --catalog <索引目录> --question "<问题>" --term <字段或函数> --json`。按 `evidence.roles` 找证据边界。追查调用方和覆盖写入，未找到引用不等于废弃。消息里有字段，只能说明客户端可能读取结果，不能据此推断服务端公式。
- 字段或函数：`xian query --index <索引目录> --kind field --q <字段>`。查函数把 `field` 换成 `func`，再用 `xian lua extract-fn --file <文件> --func <函数>` 核对。
- `runtime_generated` 或空表先查同组 `*_partN`，不能把未导出的数据当零，不执行游戏 Lua。
- 缺索引才考虑 `xian lua build --channel <渠道> --snapshot <ID>`，覆盖 Lua64 和 Lua32 独有分片。先核对快照和磁盘空间；下载外部工具或同步数据须经明确同意才加 `--yes`。

分片、构建失败或字节码检索再读 [构建与查询](references/lua-pipeline-and-probes.md)。答复注明版本、记录与关键字段，不把展示逻辑说成服务器规则。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
