# 更新记录

## 未发布

- `research run --brief` 只读核对配置与 Lua 引用，区分定义、界面、回包和实际待查的调用点。新增同名、旧表、分片及来源冲突提示；重建目录索引后可检测导表内容变化。
- 新增 `research training`：逐级核对神通研习节点、倍率变化、神通等级门槛与材料消耗。`research pvp --addition-rank` 对应仙界进阶。
- 机制检索优先查找业务代码中的读取位置，列出候选函数和证据缺口。

- 新增 `player`：离线演示、按角色记账、目标管理和消费方案比较。无需连接游戏设备。
- Windows 安装器支持 `-Lite`；`install --check` 可只读检查项目或用户级技能副本。
- 精简玩家指引和技能入口。已有用户请按[更新与检查](docs/first-run.md#更新与检查)核对旧副本。
- 重复初始化研究专题时保留已有文件；基础测试不再覆盖实机验证记录。

## 0.2.0a1 (v0.2.0-alpha.1, 2026-12-03)

本次发布为研究能力重建后的首个公开 **Alpha 预发布版本（Pre-release）**。Python 包版本遵循 PEP 440 定为 `0.2.0a1`（对应 Git Tag `v0.2.0-alpha.1`），本地存储 `SCHEMA_VERSION = 1` 保持向后兼容。

### 相比 `v0.1.2-alpha` 的主要改进

- **客户端数据源完整性改善**：`xian client sync` 与 `xian client import-dir` 支持 APK 底包（`assets/`，标记 `apk_base`）与外部热更目录（`files/`，标记 `hotfix`）双源自动合并，热更同名文件严格覆盖底包，过滤无关广告缓存与本地存档；单目录缺失底包或局部 `--include` 提取时明确标记 `incomplete: true`，新增 `xian client inspect` 核查数据源覆盖，并在 `materialize` 时校验 SHA256 防止异内容残留。
- **Lua 双位宽构建与逻辑身份去重**：新增 `xian lua build` 一键标准构建管线，自动执行 `Lua64` 全量解包与 `Lua32` 独有分片差集补全、按逻辑脚本名去重及共享增量反编译缓存；针对部分热更包中同一逻辑名同时存在小体积空壳与大体积正文的实测情况，保留字节数较大的版本并在 `lua64_content_conflicts` 与告警中如实记录冲突详情。
- **配置表导出污染修复**：`xian lua tables` 与 `lua build` 默认严格限制仅导出 `config_lua` 配置脚本，隔离跳过 `managers/`、`window/`、`logic/` 等数千个非配置业务模块，消除伪空表对索引和统计的污染（仍保留 `--include-non-config` 显式开关）。
- **全量索引与业务代码研究能力增强**：`master_index.json` 升级为全行扫描字段并集（不再仅采样首行），`function_index.json` 记录函数起止行号；新增未反编译字节码字符串/常量快搜（`xian lua bc-grep`）、大文件按函数名或行号区间精准切片（`xian lua extract-fn`）、带行号与内嵌换行切分的全文搜索（`xian search`）以及自然语言意图路由评分检索。
- **版本差异与分片表分析改善**：`xian updates records` 与 `updates report` 支持导出文件名后缀漂移自动配对及 `*_partN` 分片合表主键对比，消除分卷顺延导致的假删增；当同一主键跨分片存在不一致数值时显式标记 `status: "shard_conflict"` 与冲突 ID，避免后写覆盖静默报零变更；新增非配置业务代码差异对比 `xian updates logic-diff`。
- **资源定位与防覆盖导出**：新增 `xian assets locate` 解析 `assets_manifest.json` 按逻辑资源路径反查所属 `.unity3d` 包并支持直接导出；升级 `xian assets export` 支持贴图、Sprite、网格、Prefab 层级树（`hierarchy`）、序列化树（`typetree`）、CRI 音频与 USM 视频的防覆盖无冲突命名及可选同哈希去重清单。
- **研究工具正确性修复**：
  - **切磋拆场（`xian capture battles`）**：修正 `skill_hit` 技能 ID 下标读取位置，兼容扁平与嵌套 `attrib_update` 属性帧，默认掩码实体 RID。
  - **秘境统计与反解（`xian research mijing`）**：关联指定渠道 `skill` 表过滤非神通伤害，拦截带 `_player_pk` / `_oppo` 镜像后缀的召唤物，支持传入 `--tables` 时自动读取 `calc.lua.json` 会心系数。
  - **期望伤害与刷怪估算（`xian research pvp` / `sim-farm`）**：未知或空 `skill_classify_type` 不再默认套用神通乘区，支持结合导表动态组装技能倍率与跨境界压制；新增纯参数时间步刷怪草图 `sim-farm` 并修正引魔香加成计数。
  - **结构化活动解析（`xian events analyze`）**：自动合并 `reward_part*` 与 `item` 外键名称，区分正式排期与 `*_no_public` 模板，将奖励拆分为固定、权重、自选与分段四类，对齐可重复与不放回窗口的数学期望公式。
- **实验模型与客观事实明确区分**：所有研究与估算输出统一携带 `credibility`、`evidence_class` 与 `experimental` 元数据，严格区分客户端配置/样本计数（客观记录）、通用概率数学公式与实验性反解/连乘估算模型（标注 `not_a_proven_server_rule` / `hypothesis: true`，不冒充服务端真实结算）。
- **Skill 研究工作流重建与新增通用技术参考文档**：升级全部 9 个标准 `SKILL.md`（移除非标 frontmatter，统一跨 Shell 启动器说明与防幻觉调查顺序），并在 `skills/*/references/` 下新增 11 份通用技术参考手册（覆盖 CLI 参数、Lua 解包与分片表、配置外键体系、资源清单结构、ZM 协议边界、客户端战斗系数、秘境统计、活动模式及版本审计规范）。
- **多模拟器发现与 18 平台非侵入安装体系**：新增模块化模拟器静态发现与实例解析（覆盖 MuMu、雷电、夜神、蓝叠、逍遥、腾讯手游助手、应用宝电脑版及通用 ADB，严守不强杀/不替换现有 ADB 服务原则）；新增 18 个国内外 AI Agent 平台注册表、`xian install --dry-run`、共享物理目录去重、`--force` 自动备份清单、单技能/集合 ZIP 打包、中文/空格路径安全的跨 Shell 启动器及 Claude Desktop 本地安全只读 MCP 服务（`xian mcp-serve`）。
- **独立安装与全量数据构建验证**：在包含中文与空格的隔离目录中完成从零安装、公开源反编译器 SHA256 校验下载及两套真实客户端全量双源构建验证：
  - **正式服（`1.0.26081201`，APK + 热更双源）**：解包保留 8,613 个脚本（`Lua64` 8,046 热更 + 567 底包），反编译 8,546 个字节码 + 67 个明文（失败 0），导出 `config_lua` 配置表 3,416 张（非空 3,368、运行时生成 29、空表 19），隔离非配置脚本 5,197 个，建立函数索引 80,452 条。
  - **证道服（`1.0.26112601`，APK + 热更双源）**：解包保留 8,931 个脚本（记录 3 处同名异内容包冲突并保留较大正文），反编译 8,864 个字节码 + 67 个明文（失败 0），导出 `config_lua` 配置表 3,541 张（非空 3,491、运行时生成 31、空表 19），隔离非配置脚本 5,387 个，建立函数索引 83,567 条；并完成 `1.0.26111901` 至 `1.0.26112601` 真实周更分片合表对比复验。
- **用户试用与反馈体系**：新增公开玩家试用指南 `docs/alpha-test.md` 与 GitHub Issue 分类反馈模板。

## 0.1.2 (v0.1.2-alpha, 2026-11-08)

- **重构跨表关联查询（`xian query --link`）**：支持对 `dict` 和 `list`（含顶层数组表、嵌套字典、多层列表、奖励数组）进行带深度保护的递归遍历，返回 `source_channel`、`source_version`、`snapshot_id`、`table`、`record_key`、`field_path`、`matched_value`、`match_type` 与 `reference_confidence`。
- **区分明确引用与候选值匹配**：将跨表匹配分为 `semantic_reference`（主键或具有明确 ID/图标/奖励/消耗语义的字段引用）与 `value_match`（仅数值相等、需人工确认的候选关联），支持 `--link-mode all|semantic` 及可读文本报告。
- **完善导表数据完整性标记**：`xian lua tables`、`xian lua index` 与 `xian query --build-catalog` 区分 `nonempty`（非空配置表）、`runtime_generated`（运行时动态或 `*_partN` 分片延迟加载表，静态解析不执行 Lua 代码）、`empty`（空表）与 `logic_skipped`（逻辑代码）。
- **增强 Windows 路径与启动器兼容性**：修复 `installers/windows/xian.cmd` 在 `cmd.exe` 下的变量展开问题，同时生成 `xian.cmd`、`xian.ps1` 与 `xian`（POSIX shell）；新增 `normalize_path` 处理反斜杠、末尾引号、跨 Shell 环境变量、`/c/Users/...` 路径以及 `config.json` 单反斜杠容错。
- **补充合成回归测试**：新增覆盖跨表关联查询、导表数据完整性分类与 Windows 路径处理的单元测试。

## 0.1.1

- 反编译器改为按用户确认后，从 marsinator358/luajit-decompiler-v2 的 `Mar_24_2024` Release 下载，并核对 SHA256。仓库仍不附带 EXE。
- WorkBuddy 只安装到 `~/.workbuddy/skills/` 和项目 `.workbuddy/skills/`。上传 ZIP 的技能目录在顶层。不再把技能写进 `.codebuddy/`。
- Windows 启动器固定为 `%USERPROFILE%\.xian-skills\bin\xian.cmd`，技能文件里不再写某台电脑的绝对路径。
- 已有 adb 服务时继续用它，不再换另一个 adb.exe。`offline` 会停下来说明，而不是自动重连到另一套服务。
- 检查环境和读取版本不再被当成整包同步、抓包或进程探测的授权。
- 状态输出分开显示当前客户端版本、完整快照份数和 `version.txt` 历史行数。没有反编译器时，导表和查询不会显示成已验证。

## v0.1.0-alpha (2026-11-08)

Python 包版本：`0.1.0`

- 提供统一 CLI `xian`、内容寻址本地数据仓库（默认 `%USERPROFILE%\.xian-skills\`）与 9 个专项 Agent Skills（`xian`、`xian-setup`、`xian-client`、`xian-lua`、`xian-capture`、`xian-assets`、`xian-research`、`xian-events`、`xian-updates`）。
- 支持 Windows + MuMu 12 环境检测、ADB 自动发现、正式服（`com.leiting.xian`）与证道服（`com.leiting.m71`）版本读取、全量/增量快照提取及完整性校验。
- 支持本地 Lua AssetBundle 解密、外部反编译器调用、配置表 JSON 导出、目录索引（`catalog`）与字段/函数检索。
- 支持跨版本与跨渠道（正式服 vs 证道服）配置记录级对比、活动奖励与消耗汇总、客户端贴图/模型/CRI 音频/USM 视频导出。
- 支持经用户确认（`--yes`）的本机会话流量录制、ZM/msgpack 协议解析与上行消息解码、秘境会抗反推与 PVP 客户端系数换算，以及受确认限制的进程/Frida 模块检查。
- 支持向 Claude Code、Codex、Cursor、Kimi Code、Kiro、腾讯 WorkBuddy、豆包工作分发技能目录或生成上传 ZIP 包。
- 仓库不包含游戏客户端、账号会话、抓包产物及第三方专有二进制工具。
