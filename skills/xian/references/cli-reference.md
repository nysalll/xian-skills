# xian CLI 命令与退出码完整速查

本手册随 `xian` 技能一起分发，脱离源码仓库后仍可直接查阅。核对任意子命令最新参数可随时运行 `<启动器> <子命令> --help`。

## 1. 跨 Shell 启动器调用方式

不要假设当前工作目录在源码仓库，也不要假设 `xian` 已加入系统 `PATH`：

- **PowerShell（Windows PowerShell / PowerShell 7）**：
  ```powershell
  $xianCli = Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1"
  & $xianCli status --json
  ```
- **Windows CMD (`cmd.exe`)**：
  ```cmd
  "%USERPROFILE%\.xian-skills\bin\xian.cmd" status --json
  ```
  （若设置了 `XIAN_HOME`，改用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / MSYS2 (`sh` / `bash`)**：
  ```sh
  "${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" status --json
  ```

## 2. 退出码约定

| 退出码 | 含义 |
| --- | --- |
| `0` | 执行成功 |
| `1` | 参数或输入不合法 |
| `2` | 缺少运行环境、启动器未初始化或外部依赖未就绪 |
| `3` | 执行失败（如分区存储受限无法读取完整客户端；已有历史快照保持不变） |
| `4` | 需要用户明确授权后附加 `--yes`（或多台设备同时在线需用 `--device` 指定） |

全局参数 `--json` 与 `--config <PATH>` 可放在任意位置。

## 3. 全量子命令速查

### 环境、工具配置与平台分发

```text
xian doctor [--no-device] [--json]
xian init [--data-dir DIR] [--adb PATH] [--device SERIAL] [--emulator-type ID|auto] [--emulator-path DIR] [--emulator-instance NAME] [--decompiler PATH] [--vgmstream PATH] [--ffmpeg PATH] [--yes] [--json]
xian emulators [--type ID|FAMILY] [--json]
xian devices [--no-connect] [--json]
xian status [--no-device] [--device SERIAL] [--json]
xian verify [--device-check] [--device SERIAL] [--json]
xian tools decompiler [--install --yes] [--json]
xian cache clean --yes [--json]
xian install [--platform ID1,ID2|auto|all] [--project DIR] [--user] [--source DIR] [--force] [--dry-run] [--json]
xian platforms [--detect] [--platform ID1,ID2] [--project DIR] [--json]
xian mcp-serve
xian mcp-config [--write] [--target-config PATH] [--json]
```

### 客户端双源同步与快照完整性检查

```text
xian client discover [--device SERIAL] [--json]
xian client version [--device SERIAL] [--json]
xian client sync --channel official|zhengdao [--device SERIAL] [--include a,b] --yes [--json]
xian client pull --channel official|zhengdao [--device SERIAL] [--include a,b] --yes [--json]
xian client import-dir --channel official|zhengdao [--version VER|auto] --src DIR [--apk APK_OR_DIR] [--json]
xian client snapshots --channel official|zhengdao [--json]
xian client inspect --channel official|zhengdao [--snapshot ID|latest] [--json]
xian client diff --channel official|zhengdao --left ID --right ID [--json]
xian client materialize --channel official|zhengdao --snapshot ID --dest DIR [--json]
```

### Lua 标准一键构建、分步解析与敏捷探针

```text
xian lua build [--channel official|zhengdao] [--snapshot ID|latest] [--src DIR] [--apk PATH] [--version VER] [--output DIR] [--workers N] [--with-constants] [--json]
xian lua decode --input PATH --output DIR [--tag Lua64|Lua32] [--limit N] [--json]
xian lua decode --input FILE --output FILE --raw [--json]
xian lua decompile --input PATH --output DIR [--workers N] [--match REGEX] [--limit N] [--json]
xian lua tables --input PATH --output DIR [--workers N] [--include-non-config] [--json]
xian lua constants --input FILE_OR_DIR [--output FILE] [--json]
xian lua index [--lua DIR] [--tables DIR] [--constants DIR] --output DIR [--json]
xian lua bc-grep --root DIR --q TEXT [--regex] [--case-sensitive] [--limit N] [--json]
xian lua extract-fn --file FILE [--func NAME1,NAME2] [--lines START:END] [--output FILE] [--json]
```

### 多维检索与跨表引用追踪

```text
xian query --build-catalog TABLES_DIR --output DIR [--channel CH] [--version VER] [--snapshot ID] [--json]
xian query --catalog DIR --q TEXT [--limit N] [--json]
xian query --index DIR [--kind file|table|field|func|const] --q TEXT [--limit N] [--json]
xian query --table FILE [--field NAME --op eq|ne|gt|ge|lt|le|contains --value TEXT] [--limit N] [--json]
xian query --link ID [--tables-dir DIR | --catalog DIR] [--link-mode all|semantic] [--max-depth N] [--limit N] [--json]
xian search --root DIR --q TEXT [--regex] [--context N] [--limit N] [--json]
```

### 抓包采集、切磋拆场与资源定位导出

```text
xian capture start --session NAME [--device SERIAL] [--out DIR] [--minutes N] [--rotate-mb N] [--profile full|mijing|pvp|combat] --yes [--json]
xian capture stop [--session NAME | --out DIR] [--device SERIAL] [--json]
xian capture status [--json]
xian capture parse --pcap FILE --output FILE [--profile full|mijing|pvp|combat] [--json]
xian capture stats --jsonl FILE [--json]
xian capture battles --jsonl FILE [--no-redact] [--output FILE] [--json]
xian assets locate --q TEXT [--manifest PATH] [--bundle-dir DIR] [--channel official|zhengdao] [--snapshot ID|latest] [--regex] [--limit N] [--export DIR] [--kind all|texture|mesh|audio|video|hierarchy|typetree] [--json]
xian assets export --input PATH --output DIR [--kind all|texture|mesh|audio|video|hierarchy|typetree] [--dedupe-identical] [--limit N] [--json]
```

### 机制研究、活动分析与版本更新全审计

```text
xian research run --question TEXT --catalog DIR [--lua-root DIR] [--channel CH] [--output DIR] [--json]
xian research analyze --question TEXT [--json]
xian research init-script --name TEXT [--dir DIR] [--json]
xian research mijing --jsonl PATH [--me RID] [--tables PATH] [--channel official|zhengdao] [--skip-skills IDS] [--min-hits N] [--no-redact] [--output FILE] [--json]
xian research pvp [--hitrate N] [--dodge N] [--crit N] [--crit-resist N] [--my-dim N] [--op-dim N] [--my-ex N] [--op-ex N] [--crit-damage N] [--op-crit-defense N] [--attack N --defense N] [--dmg-bonus N] [--op-dmg-reduce N] [--classify-type TYPE] [--classify-bonus N] [--op-classify-reduce N] [--final-bonus N] [--op-final-reduce N] [--tables DIR --skill-id ID --skill-level LV --addition-rank R --user-rank UR] [--coefs FILE] [--json]
xian research sim-farm --monster-hp N --dps N [--aoe-targets N] [--spawn-capacity N] [--respawn-interval SEC] [--move-delay SEC] [--incense-bonus N] [--incense-cap N] [--duration SEC] [--json]
xian runtime probe [--device SERIAL] [--pid PID] [--frida-port PORT] --yes [--json]
xian events analyze --tables DIR [--other DIR] [--filter REGEX] [--limit N] [--output FILE] [--json]
xian updates compare --left DIR --right DIR [--json]
xian updates records --left DIR --right DIR [--relation same-channel|cross-channel] [--left-label TEXT] [--right-label TEXT] [--left-version VER] [--right-version VER] [--no-merge-shards] [--output FILE] [--json]
xian updates logic-diff --left LUA_DIR --right LUA_DIR [--output FILE] [--json]
xian updates report --left TABLES_DIR --right TABLES_DIR [--left-lua LUA_DIR] [--right-lua LUA_DIR] [--relation same-channel|cross-channel] --output FILE [--json]
xian updates history --channel official|zhengdao [--json]
```
