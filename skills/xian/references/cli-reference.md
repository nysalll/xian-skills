# xian CLI 命令与退出码速查

本文件随 `xian` 技能一起分发，脱离源码仓库（安装至用户目录或通过 ZIP 导入）后仍可直接查阅。如需核对当前版本的最新参数，始终可运行 `<启动器> --help` 或 `<启动器> <子命令> --help`。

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
- 若启动器报未初始化或目标缺失，请在 `xian-skills` 仓库目录执行 `powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1`。

## 2. 退出码约定

| 退出码 | 含义 |
| --- | --- |
| `0` | 执行成功 |
| `1` | 参数或输入不合法 |
| `2` | 缺少运行环境、启动器未初始化或外部依赖未就绪 |
| `3` | 执行失败（已有历史快照保持不变） |
| `4` | 需要用户明确授权后附加 `--yes`（或多台设备需指定 `--device`） |

全局参数 `--json` 与 `--config <PATH>` 可放在子命令前或后。

## 3. 子命令总览

### 环境、状态与平台分发

```text
xian doctor [--no-device] [--json]
xian init [--data-dir DIR] [--adb PATH] [--device SERIAL] [--emulator-type ID|auto] [--emulator-path DIR] [--emulator-instance NAME] [--yes] [--json]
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

### 客户端识别与不可覆盖快照

```text
xian client discover [--device SERIAL] [--json]
xian client version [--device SERIAL] [--json]
xian client snapshots --channel official|zhengdao [--json]
xian client diff --channel official|zhengdao --left ID --right ID [--json]
xian client materialize --channel official|zhengdao --snapshot ID --dest DIR [--json]
xian client import-dir --channel official|zhengdao --version VER --src DIR [--json]
xian client pull --channel official|zhengdao [--device SERIAL] [--include a,b] --yes [--json]
xian client sync --channel official|zhengdao [--device SERIAL] [--include a,b] --yes [--json]
```

### Lua 解密、反编译、导表与配置检索

```text
xian lua decode --input PATH --output DIR [--tag Lua64|Lua32] [--limit N] [--json]
xian lua decode --input FILE --output FILE --raw [--json]
xian lua decompile --input PATH --output DIR [--limit N] [--json]
xian lua tables --input PATH --output DIR [--json]
xian lua constants --input FILE [--output FILE] [--json]
xian lua index [--lua DIR] [--tables DIR] --output DIR [--json]
xian query --build-catalog TABLES_DIR --output DIR [--channel CH] [--version VER] [--snapshot ID] [--json]
xian query --catalog DIR --q TEXT [--limit N] [--json]
xian query --link ID [--tables-dir DIR | --catalog DIR] [--link-mode all|semantic] [--max-depth N] [--limit N] [--json]
xian query --index DIR [--kind file|table|field|func] --q TEXT [--limit N] [--json]
xian query --table FILE [--field NAME --op eq|ne|gt|ge|lt|le|contains --value TEXT] [--limit N] [--json]
xian search --root DIR --q TEXT [--limit N] [--json]
```

### 抓包、资源、机制研究、活动与版本报告

```text
xian capture start --session NAME [--device SERIAL] [--out DIR] [--minutes N] [--rotate-mb N] [--profile full|mijing|pvp|combat] --yes [--json]
xian capture stop [--session NAME | --out DIR] [--device SERIAL] [--json]
xian capture status [--json]
xian capture parse --pcap FILE --output FILE [--profile full|mijing|pvp|combat] [--json]
xian capture stats --jsonl FILE [--json]
xian assets export --input PATH --output DIR [--kind all|texture|mesh|audio|video] [--limit N] [--json]
xian research run --question TEXT --catalog DIR [--channel CH] [--output DIR] [--json]
xian research analyze --question TEXT [--json]
xian research init-script --name TEXT [--dir DIR] [--json]
xian research mijing --jsonl FILE [--me RID] [--json]
xian research pvp [--hitrate N] [--dodge N] [--crit N] [--crit-resist N] [--my-dim N] [--op-dim N] [--my-ex N] [--op-ex N] [--crit-damage N] [--op-crit-defense N] [--coefs FILE] [--json]
xian runtime probe [--device SERIAL] [--pid PID] [--frida-port PORT] --yes [--json]
xian events analyze --tables DIR [--other DIR] [--output FILE] [--json]
xian updates compare --left DIR --right DIR [--json]
xian updates report --left DIR --right DIR --output FILE [--json]
xian updates records --left DIR --right DIR [--relation cross-channel|same-channel] [--left-label TEXT] [--right-label TEXT] [--left-version VER] [--right-version VER] [--output FILE] [--json]
xian updates history --channel official|zhengdao [--json]
```
