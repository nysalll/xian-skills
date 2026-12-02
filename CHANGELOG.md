# 更新记录

## Unreleased

- **扩充主流安卓模拟器与标准 ADB 设备兼容层（18 类注册项）**：新增模块化模拟器适配包 `src/xian_skills/device/emulators/`，在保留 MuMu 12（兼容 3.x/4.x `shell\` 与 5.x `nx_main\`，历史真机已验证基准 `real_device_verified: true`）的基础上，新增支持 MuMu X / MuMu 6、雷电模拟器（LDPlayer 3 / 4 / 9 / 14）、夜神模拟器（Nox 32 / 64 位）、蓝叠模拟器（BlueStacks 4 / 5 / Hyper-V 国际版与国内版）、逍遥模拟器（MEmu）、腾讯手游助手（GameLoop）、腾讯应用宝电脑版（Androws 5.10.56+）、Android Studio AVD、USB Android 实体机及通用标准 ADB 设备兜底（新增适配均诚实标记 `real_device_verified: false`）。
- **实现非侵入式 Windows 注册表路径发现与多实例配置解析器**：按需只读调用标准库 `winreg`（兼容 `HKCU`/`HKLM` 及 32/64 位 `WOW6432Node` 视图，严禁读取 `UserAssist`/`MuiCache` 隐私历史），支持自定义盘符、中文空格括号路径、重复目录去重与卸载残留过滤；内置多编码容错的 `.vbox`/`.nemu`/`.memu` XML 转发端口解析、MuMu 12 `vm_config.json` 与桥接状态解析、雷电 `leidian<N>.config` 解析及蓝叠 `bluestacks.conf` 动态端口解析，严格区分配置已确认端口（`confirmed`）与公式候选端口（`candidate`）。
- **升级非侵入式 ADB 防冲突与多设备选择机制**：复用正在运行的 `adb.exe` / `HD-Adb.exe` / `nox_adb.exe` / `adb_server.exe`，绝不执行 `adb kill-server` 或替换模拟器自带 `adb.exe`；多套 ADB 进程同时存在时不调用 `adb`，避免不同版本客户端重启现有服务。雷电候选端口不与 `emulator-NNNN` 合并，只有配置明确记录的已确认配对才视为同一实例。共享候选端口冲突标为 `ambiguous`，拦截非本机地址自动连接，并诊断 `unauthorized`。多台独立设备同时在线时不偏袒任何品牌，统一返回退出码 `4`。
- **新增模拟器诊断 CLI、配置向后演进与 12 层能力状态模型**：新增 `xian emulators [--type]`、`xian devices [--no-connect]` 及 `xian init --emulator-type / --emulator-path / --emulator-instance`（完全向后兼容旧版 `config.json`）；在 `doctor`、`status` 与 `client discover` 中输出分层能力状态，确保无 Root / 无 `tcpdump` 模拟器不影响版本读取、快照提取与离线导表查询；新增 4 套隔离合成测试模块与专题手册 `docs/emulators.md`。
- **扩充全平台 AI Agent 技能注册表与轻量检测（18 个平台）**：新增单一权威注册表 `src/xian_skills/install/registry.py`，在保留原有 `claude-code`、`codex`、`cursor`、`kimi-code`、`kiro`、`workbuddy`、`doubao-work` 7 个平台 ID 向后兼容的基础上，新增支持 `qoder`（国际版）、`qoder-cn`（国内版）、`lingma`（通义灵码）、`qwen-code`（Qwen Code CLI）、`trae`（国际版 IDE / SOLO / CLI）、`trae-cn`（国内版 IDE）、`codebuddy`（腾讯云代码助手 IDE / CLI，与 `workbuddy` 严格分离）、`zcode`（智谱 ZCode）、`gemini-cli`（Google Gemini CLI）、`antigravity`（Google Antigravity App / IDE / CLI）与 `claude-desktop`（Claude Desktop）；提供 `xian platforms --detect` 客户端轻量探测（自动区分真实客户端安装证据与 `residual-skills-only` 历史残留）。
- **重构非侵入式安装管道、共享物理路径去重与 `--dry-run`**：重构 `src/xian_skills/install/apply.py` 为 7 步安装管道；默认 `--platform auto` 仅对已检测到的客户端或共享 `.agents/skills/` 写入（显式 `--platform all` 才写入全部平台）；对映射到同一物理目录的多平台目标（如项目级 `.qoder/skills/`、`.trae/skills/`、`.agents/skills/`）在执行前归一化合并，确保同一物理目录只执行一次复制与一次 `--force` 备份，并写入 `backup/manifest.jsonl` 备份溯源清单；新增同客户端跨目录重复副本提醒（`duplicate_warnings`）与零副作用预览模式 `xian install --dry-run` / `install.ps1 -DryRun`。
- **升级多布局上传 ZIP 打包**：保留 `dist/xian-skills-workbuddy.zip` 与 `dist/xian-skills-doubao-work.zip` 顶层多技能集合包兼容性的同时，为 Claude Desktop 原生上传与豆包工作单技能导入新增生成 `dist/claude-desktop/<skill>.zip` 与 `dist/doubao-work/<skill>.zip` 共 9 个独立单技能包（每个 ZIP 顶层仅含 `<skill>/SKILL.md` 及对应 `references/`），并拦截符号链接、路径越界与敏感数据文件。
- **新增 Claude Desktop 安全只读本地 MCP 服务**：新增纯标准库实现的 `src/xian_skills/mcp/`（`xian mcp-serve` 与 `xian mcp-config [--write]`），仅暴露版本、状态摘要、快照列表、目录索引查询、导表筛选/关联与客户端 PVP 系数换算 6 个只读工具，严格拦截 `--yes` 操作、任意命令、绝对路径/`..` 穿越与 `captures/` 目录读取，并对路径与敏感令牌自动脱敏。
- **修复 Windows 中文/空格路径与跨 Shell 启动器体系**：新增 `src/xian_skills/install/launcher.py` 统一生成 `<XIAN_HOME>/launcher.json`、`bin/xian.cmd`（纯 ASCII 脚本 + UTF-8 代码页切换与恢复 + 括号安全调用 + 防递归）、`bin/xian.ps1`（UTF-8 BOM + 字面量路径安全读取）与 `bin/xian`（POSIX sh，供 Git Bash 使用）；修复 `installers/windows/install.ps1` 原先用 `-Encoding ascii` 损坏中文用户路径的问题，并新增 `-Platform`、`-DryRun`、`-AddToPath` 参数。
- **解耦 `XIAN_HOME`、`USERPROFILE` 与 `XIAN_DATA` 作用域**：新增 `user_profile_dir()`，修复自定义 `XIAN_DATA` 时 `backup/`、`dist/`、`install.json`、`bin/` 误写入 `data_dir.parent` 的路径错位缺陷，确保操作系统用户技能目录始终位于真实用户主目录，应用管理产物始终位于 `home_dir()`。
- **规范化全部 9 个 `SKILL.md` 为跨平台开放标准**：移除非标准 frontmatter 字段 `whenToUse`（合并入精炼 `description`），新增 `skills/xian/references/cli-reference.md` 消除对仓库外部 `docs/cli.md` 的隐式依赖，并为全部 9 个技能补充自包含的 PowerShell / Windows CMD / Git Bash 跨 Shell 启动器调用说明。
- **补充全量隔离回归测试与多平台文档体系**：新增 `test_platforms.py`、`test_install.py`、`test_skill_format.py`、`test_launchers.py`、`test_mcp.py`，完整更新中英文 `README`、`docs/platforms.md` 及全部关联文档。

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
