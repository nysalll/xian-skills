# 跨技能闭环研究工作流（11 步标准链路）

面对复杂的《一念逍遥》机制、数值或版本研究问题时，不要停留在单表字面查询，按以下闭环推进：

## 1. 环境与数据源完整性预检
1. 运行 `xian status --json` 查看本机虚拟环境、反编译器状态、已同步快照与索引。
2. 对拟使用的快照运行 `xian client inspect --channel official|zhengdao --json`，确认 `complete: true` 且同时包含 `apk_base`（APK 底包未热更资产，如 `celebrity*`、`daobao*`、`curve.lua`）与 `hotfix`（外部热更目录）。若仅含局部文件或缺失底包，在结论中明确标注数据缺口，严禁将“底包未同步”误判为“客户端不存在或已删除”。

## 2. 一键标准双位宽构建（替代手工单边解包）
- 若目标快照尚未完成导表与建索引，优先运行：
  ```text
  xian lua build --channel official --snapshot latest --json
  ```
- 该管线会自动从快照 `blobs/` 执行：**`Lua64` 全量（`hotfix > apk_base` 逻辑脚本覆盖）+ `Lua32` 独有逻辑表差集补全 → 增量反编译缓存 → 仅导出 `config_lua/` 配置表（隔离 `managers/`/`window/` 业务模块）→ 全字段并集 `master_index.json` + 带行号 `function_index.json` + `catalog.json`**。

## 3. 问题拆解与多维检索定位
1. **术语映射**：查阅 [system-table-map.md](system-table-map.md) 或运行 `xian query --catalog <索引目录> --q "<问题或中文名>" --json` 定位候选表。
2. **字段与主键检索**：
   - 查某英文字段出现在哪些表：`xian query --index <索引目录> --kind field --q <字段名> --json`
   - 查跨表 ID 引用链：`xian query --link <ID> --tables-dir <导表目录> --link-mode semantic --json`
   - 查长说明文本（如 `helper_tip.lua` 内嵌 `\n` 段落）：`xian search --root <导表或源码目录> --q "<关键词>" --json`
3. **分片表合并意识**：遇到 `data_status: "runtime_generated"`（顶层 `entries=0`）的主表（如 `reward.lua`、`celebrity_levels.lua`、`temple_refresh_new.lua`），数据位于同目录的 `*_part1..N.lua.json`，必须合并全部分片后再统计。

## 4. 客户端代码级语义核证
- 配置表只给出数值，字段**如何生效、按加法还是独立乘区计算**由客户端 Lua 代码决定：
  1. 若尚未全量反编译，用 `xian lua bc-grep --root <字节码目录> --q "<字段名>"` 毫秒级定位引用脚本；
  2. 用 `xian query --index <索引目录> --kind func --q "<函数关键词>"` 查函数所在文件与行号；
  3. 用 `xian lua extract-fn --file <Lua文件> --func <函数名>`（或 `--lines start:end`）精准切取目标函数阅读逻辑。

## 5. 定量建模与实战抓包交叉验证
- **PVP 与技能倍率**：用 `xian research pvp`（支持传入 `--tables` 与 `--skill-id` 动态组装倍率，传入 `--attack`/`--defense` 计算完整期望伤害流水线）。
- **秘境怪物反推与刷怪效率**：对用户授权的秘境 `cap.jsonl` 运行 `xian research mijing` 获取分怪气血档位、神通暴击率、50% 封顶判定、Wilson 95% 安全会抗上界与普攻反解物攻；用 `xian research sim-farm` 模拟刷怪吞吐与合格 DPS。
- **活动与礼包拆解**：用 `xian events analyze` 展开 `reward_part*` 外键、区分必得/概率/自选与证道 `*_no_public` 排期；复杂凑档或蒙特卡洛模拟通过 `xian research init-script --name <专题>` 在研究目录 `outputs/` 中编写可复现验算脚本。
- **周更全量审计**：同时运行 `xian updates records --relation same-channel`（自动处理后缀漂移与 `*_partN` 合表）、`xian updates logic-diff`（捕获非配置 Lua 公式/规则改动）和 `xian assets locate`（按 `assets_manifest.json` 定位新图标/立绘）。

## 6. 四级证据分层输出规范
所有研究回答必须严格区分四类证据，并附带 `表名:主键:字段`、`Lua路径:行号`、数据渠道与版本号：
1. **已确认事实**：本地配置表、反编译代码或抓包帧直接观测到的客观记录。
2. **有证据支持的推断**：基于客户端公式推导或样本统计区间（如 Wilson 95% CI）得出的结论，注明前提条件。
3. **待验证假设**：客户端存在字段但缺乏服务端结算样本确认的机制，给出受控切磋或秘境抓包验证方案。
4. **当前无法判断**：纯服务端黑盒状态、样本量不足或本地快照不完整导致的未知项。
