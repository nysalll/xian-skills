# 命令参考（CLI Reference）

全局选项 `--json` 和 `--config <PATH>` 可以写在子命令前面或后面。

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 1 | 参数或输入不成立 |
| 2 | 缺运行环境或外部依赖 |
| 3 | 执行失败（如分区存储受限无法读取完整客户端；已有历史快照保持不变） |
| 4 | 需要 `--yes` 明确授权，或存在多台在线设备需用 `--device` 指定 |

## 环境、工具路径配置、多平台安装与本地 MCP

```text
xian doctor [--no-device]
xian init [--data-dir DIR] [--adb PATH] [--device SERIAL] [--emulator-type ID|auto] [--emulator-path DIR] [--emulator-instance NAME] [--decompiler PATH] [--vgmstream PATH] [--ffmpeg PATH] [--yes]
xian emulators [--type ID|FAMILY]
xian devices [--no-connect]
xian status [--no-device] [--device SERIAL]
xian verify [--device-check] [--device SERIAL]
xian tools decompiler [--install --yes]
xian cache clean --yes
xian install [--platform auto|all|a,b] [--project DIR] [--user] [--source DIR] [--force] [--dry-run]
xian platforms [--detect] [--platform a,b] [--project DIR]
xian mcp-serve
xian mcp-config [--target-config FILE] [--write]
```

- `init` 写入 `config.json`（支持保存 `data_dir`、`adb_path`、`device`、`emulator_*`、`decompiler_path`、`vgmstream_path`、`ffmpeg_path`），并在 `XIAN_HOME` 下生成跨 Shell 启动器（`bin\xian.ps1`、`bin\xian.cmd`、`bin/xian`）。`init --yes` 仅在虚拟环境内安装 `msgpack`、`pycryptodome` 和 `UnityPy`。
- `install` 默认按 `--platform auto` 非侵入分发全部 9 个技能及其 `references/` 领域手册；`--dry-run` 仅预览不写盘。
- `mcp-serve` 启动基于标准库 stdio 的本地只读 MCP 服务（严格隔离 `captures/` 且禁用所有 `--yes` 写操作）。

## 客户端双源同步与快照完整性检查

```text
xian client discover [--device SERIAL]
xian client version [--device SERIAL]
xian client sync --channel official|zhengdao [--device SERIAL] [--include a,b] --yes
xian client pull --channel official|zhengdao [--device SERIAL] [--include a,b] --yes
xian client import-dir --channel official|zhengdao [--version VER|auto] --src DIR [--apk APK_OR_DIR]
xian client snapshots --channel official|zhengdao
xian client inspect --channel official|zhengdao [--snapshot ID|latest]
xian client diff --channel official|zhengdao --left ID --right ID
xian client materialize --channel official|zhengdao --snapshot ID --dest DIR
```

- 整包 `sync` 与双源 `import-dir` 自动合并 APK 底包 `assets/`（`apk_base`）与外部热更 `files/`（`hotfix` 严格覆盖 `apk_base`），过滤 `.pangle_d` 缓存、`assets/bin/` 与本地存档。
- `--include` 局部拉取或单源受限快照会标记为 `incomplete: true`，`client inspect` 可核查数据源覆盖与分类文件数。

## Lua 标准一键构建、代码探针与多维查询

```text
xian lua build [--channel official|zhengdao] [--snapshot ID|latest] [--src DIR] [--apk PATH] [--version VER] [--output DIR] [--workers N] [--with-constants]
xian lua decode --input PATH --output DIR [--tag Lua64|Lua32] [--limit N]
xian lua decode --input FILE --output FILE --raw
xian lua decompile --input PATH --output DIR [--workers N] [--match REGEX] [--limit N]
xian lua tables --input PATH --output DIR [--workers N] [--include-non-config]
xian lua constants --input FILE_OR_DIR [--output FILE]
xian lua index [--lua DIR] [--tables DIR] [--constants DIR] --output DIR
xian lua bc-grep --root DIR --q TEXT [--regex] [--case-sensitive] [--limit N]
xian lua extract-fn --file FILE [--func NAME1,NAME2] [--lines START:END] [--output FILE]
xian query --build-catalog TABLES_DIR --output DIR [--channel CH] [--version VER] [--snapshot ID]
xian query --catalog DIR --q TEXT [--limit N]
xian query --index DIR [--kind file|table|field|func|const] --q TEXT [--limit N]
xian query --table FILE [--field NAME --op eq|ne|gt|ge|lt|le|contains --value TEXT] [--limit N]
xian query --link ID [--tables-dir DIR | --catalog DIR] [--link-mode all|semantic] [--max-depth N] [--channel CH] [--version VER] [--snapshot ID] [--limit N]
xian search --root DIR --q TEXT [--regex] [--context N] [--limit N]
```

- `lua build` 直接从快照 `blobs/` 或本地目录完成 `Lua64` 全量 + `Lua32` 独有分片差集补全、增量反编译缓存、仅导 `config_lua` 配置表、构建全行字段并集 `master_index.json` + 带行号 `function_index.json` + `catalog.json`，并同步更新 `<data_dir>/indexes/<channel>/`。

## 抓包采集、切磋拆场与资源清单定位导出

```text
xian capture start --session NAME [--device SERIAL] [--out DIR] [--minutes N] [--rotate-mb N] [--profile full|mijing|pvp|combat] --yes
xian capture stop [--session NAME | --out DIR] [--device SERIAL]
xian capture status
xian capture parse --pcap FILE --output FILE [--profile full|mijing|pvp|combat]
xian capture stats --jsonl FILE
xian capture battles --jsonl FILE [--no-redact] [--output FILE]
xian assets locate --q TEXT [--manifest PATH] [--bundle-dir DIR] [--channel official|zhengdao] [--snapshot ID|latest] [--regex] [--limit N] [--export DIR] [--kind all|texture|mesh|audio|video|hierarchy|typetree]
xian assets export --input PATH --output DIR [--kind all|texture|mesh|audio|video|hierarchy|typetree] [--dedupe-identical] [--limit N]
```

## 机制研究、活动外键拆解与版本更新全审计

```text
xian research run --question TEXT --catalog DIR [--lua-root DIR] [--channel CH] [--output DIR]
xian research analyze --question TEXT
xian research init-script --name TEXT [--dir DIR]
xian research mijing --jsonl PATH [--me RID] [--tables PATH] [--channel official|zhengdao] [--skip-skills IDS] [--min-hits N] [--no-redact] [--output FILE]
xian research pvp [--hitrate N] [--dodge N] [--crit N] [--crit-resist N] [--my-dim N] [--op-dim N] [--my-ex N] [--op-ex N] [--crit-damage N] [--op-crit-defense N] [--attack N --defense N] [--dmg-bonus N] [--op-dmg-reduce N] [--classify-type TYPE] [--classify-bonus N] [--op-classify-reduce N] [--final-bonus N] [--op-final-reduce N] [--tables DIR --skill-id ID --skill-level LV --addition-rank R --user-rank UR] [--coefs FILE]
xian research sim-farm --monster-hp N --dps N [--aoe-targets N] [--spawn-capacity N] [--respawn-interval SEC] [--move-delay SEC] [--incense-bonus N] [--incense-cap N] [--duration SEC]
xian runtime probe [--device SERIAL] [--pid PID] [--frida-port PORT] --yes
xian events analyze --tables DIR [--other DIR] [--filter REGEX] [--limit N] [--output FILE]
xian updates compare --left DIR --right DIR
xian updates records --left DIR --right DIR [--relation same-channel|cross-channel] [--left-label TEXT] [--right-label TEXT] [--left-version VER] [--right-version VER] [--no-merge-shards] [--output FILE]
xian updates logic-diff --left LUA_DIR --right LUA_DIR [--output FILE]
xian updates report --left TABLES_DIR --right TABLES_DIR [--left-lua LUA_DIR] [--right-lua LUA_DIR] [--relation same-channel|cross-channel] --output FILE
xian updates history --channel official|zhengdao
```

客户端系数与展示逻辑不代表服务器最终权威结算；所有研究命令输出中的可信度边界与 `limitation` 必须保留。
