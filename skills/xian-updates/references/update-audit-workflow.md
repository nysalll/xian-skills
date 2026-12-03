# 客户端版本更新与跨渠道差异全审计规程

## 1. 严格区分两种对比关系（`--relation`）

在执行任何配置或代码对比前，必须确认左右两侧快照的渠道与版本关系：
1. **同渠道前后版本演进（`--relation same-channel`）**：如证道服上一包 vs 最新热更包，用于生成周更增量清单。
2. **正式服 vs 证道服横向对比（`--relation cross-channel`）**：证道服常包含先行测试活动（`*_no_public`）与实验性调整，横向差异代表两服当前进度差，不代表单次热更删除或新增。

## 2. 对比前必做快照完整性校验（防假删增铁律）

运行对比前，先对左右两侧快照执行 `xian client inspect --channel <渠道> --snapshot <ID> --json`：
- 若旧快照包含 `apk_base + hotfix`，而新快照仅拉取了局部 `--include` 或缺失 `apk_base`，直接对比会把 700+ 张底包静态表（如 `celebrity*`、`daobao*`）误判为“新版本整表删除”！
- `xian updates records` 内置了底包特征表（canary tables）完整性告警：一旦出现 `completeness_warnings`，必须先补齐完整快照，严禁把数据源残缺写成游戏更新结论。

## 3. 配置表精准增量审计（后缀漂移配对 + 分卷合表）

直接按物理 JSON 文件名逐文件对比会产生两大严重假阳性，必须使用 `xian updates records`（默认已开启归一化与合表）：
1. **字节码文件名尾缀漂移自动配对**：
   - 热更重编译常导致解包出的尾缀字符变化（例如 `reward_part2.lua4.lua.json` $\to$ `reward_part2.lua5.lua.json`、`dress_new_part2.luau.lua.json` $\to$ `dress_new_part2.luat.lua.json`）。
   - 工具会自动将两者归一化为逻辑表名 `reward_part2.lua`、`dress_new_part2.lua` 配对比较，并记入 `summary.suffix_renamed_pairs`，绝不误报整表删增。
2. **`*_partN` 分片组自动合并后再做键值 Diff**：
   - 在 `reward_part1..40`、`dress_new_part1..6`、`inner_skill_levels_part1..N` 等分片表中，向第 11 卷插入 2 条新活动奖励会导致第 11～40 卷末尾记录依次向后顺延平移！
   - 若逐卷对比，分卷平移会看起来像大量删除又新增。`xian updates records` 先把同组全部分片按主键合并再比较。
   - 同一个主键若在多个分片里的值不一样，结果是 `shard_conflict`，并列出冲突主键。后一个分片的值只用于继续比较，不能把它当成已经核对过的净变更。看到 `shard_conflict` 或 `shard_conflict_ids` 时，要打开对应分片，不能只报新增和删除条数。

## 4. 非配置 Lua 业务逻辑代码审计（`xian updates logic-diff`）

许多重要机制改动（如赛事晋级名额调整、洞府吐纳速率计算公式修改、新系统开关、新窗口交互）并不改配置表，而是直接修改 `managers/`、`window/`、`controls/`、`messages/` 下的 Lua 逻辑代码！
- 执行命令：
  ```text
  xian updates logic-diff --left <旧版工作区或src> --right <新版工作区或src> --output <logic_diff.md> --json
  ```
- 工具会自动跳过 `config_lua/`，剥离 `-- chunkname` 尾缀差异噪音，定位真正发生逻辑修改的模块、变更函数名（`changed_functions`）、新增函数名（`added_functions`）及新增中文提示词。

## 5. 新增美术、图标、音频与视频资产联动追溯

当更新中发现新增道具、新外观（`dress_new`）或新活动窗口时：
1. 从新增记录读取 `icon` 或资源名，在 `icon_path.lua.json` 中查出逻辑路径（如 `Assets/UI/Icons/ItemNew/N757000.png`）；
2. 运行 `xian assets locate --q N757000 --channel zhengdao --export <导出目录>`，通过 `assets_manifest.json` 精准定位所属 `.unity3d` 包并无覆盖导出贴图。
