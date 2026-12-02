---
name: xian-lua
description: >-
  构建《一念逍遥》双位宽（Lua64+Lua32独有）标准反编译与 config_lua 导表管线，并提供字节码搜索、函数切片、全字段索引与跨表引用检索。
  当用户要解密反编译 Lua、导出配置表、查字段/函数行号或检索道具神通配置时使用。
---

# xian-lua

动手前必读 [references/lua-pipeline-and-probes.md](references/lua-pipeline-and-probes.md)，了解 `Lua64 + Lua32` 非对称分片补全、`config_lua` 隔离与 `*_partN` 合表规则。

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian lua --help`、`xian query --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 标准一键构建与敏捷代码探针（推荐）

拿到客户端快照或本地目录后，**优先使用 `xian lua build`**，不要只解单边 `Lua64`（会漏掉约 200 张 `Lua32` 独有分片表），也不要把 `managers/` 代码混导成假配置表：

```text
xian lua build --channel official --snapshot latest --json
xian lua build --src <本地files目录> [--apk <base.apk>] --channel official --json
xian lua bc-grep --root <字节码目录> --q "<属性键或协议名>" --json
xian lua extract-fn --file <Lua源码文件> [--func <函数名> | --lines 1200:1280] --json
xian lua constants --input <字节码文件或目录> --output <constants.json> --json
```

分步底层命令（需要局部调试时使用）：
```text
xian lua decode --input <Lua目录> --output <字节码目录> --tag Lua64
xian lua decompile --input <字节码目录> --output <源码目录> [--match "<正则>"]
xian lua tables --input <源码/config_lua目录> --output <JSON目录>
xian lua index --lua <源码目录> --tables <JSON目录> --output <索引目录>
```

## 多维配置与源码查询矩阵

```text
xian query --catalog <索引目录> --q "<自然语言问题或中文名称>" --json
xian query --index <索引目录> --kind field --q <英文字段名> --json
xian query --index <索引目录> --kind table --q <表名关键词> --json
xian query --index <索引目录> --kind func --q <函数名关键词> --json
xian query --table <某表.json> --field <字段> --op eq|ne|gt|ge|lt|le|contains --value <值> --json
xian query --link <记录ID> --tables-dir <导表目录> --link-mode semantic --json
xian search --root <导表或源码目录> --q "<关键词>" --context 2 --json
```

- `master_index.json` 采集全表所有记录的字段并集（不会漏掉稀疏高阶记录字段），`function_index.json` 记录精确 `文件:行号`。
- 遇到 `data_status: "runtime_generated"`（顶层 `entries=0`）的主表时，真实记录位于同目录 `*_part1..N.lua.json`，须合并全部分片读取，严禁执行不受信任的游戏 Lua 代码。

## 反编译器授权边界

仓库不附带反编译器。未配置时先运行 `xian tools decompiler` 向用户展示仓库来源、许可证与 SHA256，获明确同意后再执行 `xian tools decompiler --install --yes`（或通过 `xian init --decompiler <路径>` 指定本地已校验副本）。
