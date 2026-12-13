# 命令参考（CLI Reference）

全局选项 `--json` 和 `--config <PATH>` 可以写在子命令前面或后面。

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 1 | 参数或输入不成立 |
| 2 | 命令行用法错误、缺运行环境或外部依赖 |
| 3 | 执行失败，或 `install --check` 检测到副本缺失、内容不同 |
| 4 | 需要 `--yes` 明确授权，或存在多台在线设备需用 `--device` 指定 |

下文 `xian` 代表仓库内的 `.\.venv\Scripts\xian.exe` 或已安装的启动器。已有数据可直接跳到[神通研习](#神通研习)或[机制研究](#机制研究活动与版本更新)。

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
xian install [--platform auto|all|a,b] [--project DIR] [--user] [--source DIR] [--force] [--dry-run | --check]
xian platforms [--detect] [--platform a,b] [--project DIR]
xian mcp-serve
xian mcp-config [--target-config FILE] [--write]
```

- `init` 写入 `config.json`（支持保存 `data_dir`、`adb_path`、`device`、`emulator_*`、`decompiler_path`、`vgmstream_path`、`ffmpeg_path`），并在 `XIAN_HOME` 下生成跨 Shell 启动器（`bin\xian.ps1`、`bin\xian.cmd`、`bin/xian`）。`init --yes` 仅在虚拟环境内安装 `msgpack`、`pycryptodome` 和 `UnityPy`。
- `install` 默认按 `--platform auto` 非侵入分发全部 9 个技能及其 `references/` 领域手册；`--dry-run` 仅预览不写盘。
- `install --check` 只对比指定范围的目录和源码，包括参考文件，不写安装记录。与 `--force` 互斥。ZIP 导入状态需在客户端确认。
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

## 从配置定位图标

![研习心得的道具 ID 74009 对应图标 65021，琳琅仙玉 708400 对应 N708400，天罚的技能 ID 12084 对应 20421](assets/icon-lookup.webp)

先在 `item` 或 `skill` 里找记录，再拿 `icon` 查资源清单。比如研习心得是道具 `74009`，但它用的是 `Item/65021.png`。琳琅仙玉的 `N708400` 要保留字母前缀。

```powershell
xian assets locate --manifest .\assets_manifest.json --bundle-dir .\Bundle --q "Icons/Item/65021.png" --json
```

在自己的客户端文件目录运行，核对 `asset_path` 和 `bundle_name`。若 `local_bundle_path` 为空，说明找到了清单记录，尚未定位到本地资源包。这条命令不导出图片。

## 神通研习

用同一版本的 `skill` 与 `skill_training` 导表。先查名称、职业和技能 ID，确认研习等级与神通等级。以下只读比较研习 9 → 10 → 11：

```text
xian research training --tables <导表目录> --skill-id 5134 --from-level 9 --to-level 11 --json
```

`steps` 列出每级的门槛、材料、倍率列、沿用的节点和相对上一级的变化。只统计当前等级之后的消费；`cost_by_item` 为空值时检查 `unknown_cost_levels`。遇到状态类神通要另查 `apply_status`，倍率不变不等于没有收益。

按 `type` 选 `hp_attack_scale` 或 `mp_attack_scale`，再加不超过目标级的最近节点值。请用当前版本 `skill_mgr` 的读取逻辑核实此算法。`research pvp --addition-rank` 是仙界进阶阶数，不能代替研习等级。

## 机制研究、活动与版本更新

日常核对先用只读摘要，不写报告、不做全目录 ID 反查。省略 `--term` 时自动选词；指定时按大小写检索，可重复传入：

```powershell
xian research run --brief --catalog .\catalog --question "心魔上限没改，提示为什么变了？" --term pvp_demon_limit --term in_demon_punish --json
```

先看 `evidence.summary`、`warnings` 和每个键的 `terms`，再按 `consumer_candidates` 的文件和行号读完整函数。`insufficient` 是证据不足，`config_only` 只匹配到记录，`indirect_only` 只有间接线索，`client_candidate` 仍需核实调用和输出。角色按静态线索分类，不能判断运行时可达性。`mechanic_verified: false` 表示工具未验证，不代表机制失效；`server_rule: unknown` 不能改写成服务端公式。

新建的 catalog 保存导表指纹。研究命令会核对抽查表的内容、索引与可用构建报告。发现冲突时停止，旧索引缺指纹时提示重建。去掉 `--brief` 可将证据和报告写入 `--output` 目录。

```text
xian research run --question TEXT --catalog DIR [--term KEY ...] [--lua-root DIR] [--channel CH] [--brief | --output DIR]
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

## 个人账本与目标试算

可选。按 `--profile 角色代号`（缺省为“默认”）和资源分开记账。`xian player demo` 仅用内存示例。

```text
xian player record --item 研习心得 --date 2025-01-01 --opening 30 --income 6
xian player record --item 研习心得 --date 2025-01-02 --expense 12
xian player goal --item 研习心得 --target 48
xian player plan --item 研习心得 --days 7 --spend 12 --spend 24
```

- `record` 保存全天合计，首日须给期初余额。日期默认今天，收支默认 0，数量均为非负整数。可补记首日至今天的缺日。重复提交不累加；更正时用 `--replace` 给完整合计。若导致某天余额为负则回滚。
- `goal` 保存目标总量。`plan` 只读，每个 `--spend` 独立试算，超过余额即不可行。
- 余额取全部记录，日均净增按最后记录日往前 `--days` 天内的实际覆盖天数计算（默认 7，可选 1–366）。缺日、不足两天或净增非正时不预测；可用 `--daily` 指定假设。`--json` 中 `days: null` 表示无法预测，`0` 表示已达标。
