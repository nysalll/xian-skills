# xian-skills

面向《一念逍遥》玩家的开放式 AI 辅助本机游戏数据研究工具与跨平台 Agent 技能集（当前预发布版本：`v0.2.0-alpha.1` / Python 包版本 `0.2.0a1`）。

`xian-skills` 在玩家自己的 Windows 电脑上本地运行，协助你或你的 AI Agent 连接本机安卓模拟器 / 标准 ADB 设备、管理正式服（`com.leiting.xian`）与证道服（`com.leiting.m71`）客户端数据、合并 APK 底包与热更资源、解密并反编译 Lua 脚本、导出配置表与构建全量索引、检索配置与业务代码、开展跨表数据关联与版本差异分析、按清单定位与无覆盖导出客户端资源，并在用户授权后解析本机会话抓包或运行带假设标注的数学统计与估算模型。

> **项目定位与证据边界**
> - 本项目交付**通用数据研究工具链与 AI 自主研究工作流**，**不提供**作者个人研究报告、养成强弱排名、氪金推荐或未经验证的游戏机制结论。
> - 客户端配置表与反编译 Lua 源码仅反映客户端本地展示、状态机与本地校验逻辑，**不等同于服务端实际结算逻辑**。
> - 实验研究模型（如期望伤害连乘、秘境会抗与物攻反解、活动保底抽数估算、刷怪时间步草图）均显式标注假设、适用条件与证据等级（`experimental: true`），不可当作已被证实的服务端规则。
> - 本项目当前处于公开 **Alpha（Pre-release）** 阶段，不声称能够准确解析所有游戏机制，也不声称与任何个人研究工作区完全等效。
> - 仓库不包含任何游戏客户端资产、账号凭据、会话抓包或未授权第三方二进制程序，`xian` CLI 本身不会向任何外部服务器上传玩家数据。普通玩家试用指南与反馈入口见 [docs/alpha-test.md](docs/alpha-test.md)。

---

## 1. 核心交付能力

- **客户端数据获取与管理**：支持 MuMu（12 / X / 6）、雷电（3 / 4 / 9 / 14）、夜神（32 / 64 位）、蓝叠（4 / 5 / Hyper-V 国际版与国内版）、逍遥（MEmu）、腾讯手游助手（GameLoop）、应用宝电脑版及通用标准 ADB 设备（详见 [docs/emulators.md](docs/emulators.md)），识别正式服与证道服版本，按内容寻址保存不可覆盖历史快照，并提供 `client inspect` 完整性核验。
- **APK 底包和热更资源合并**：`client sync` 与双源 `client import-dir` 自动拉取并合并 APK 底包（`assets/`）与外部热更目录（`files/`），热更文件严格优先于同名底包文件，单目录缺失底包时明确标记 `incomplete: true`。
- **Lua 解析、反编译、导表和索引**：`xian lua build` 一键执行 `Lua64` 全量解包 + `Lua32` 独有分片差集补全、按逻辑身份去重（同名异内容冲突记录告警并保留较大正文）、增量反编译缓存、严格隔离仅导出 `config_lua` 配置表，并构建全行字段并集 `master_index.json`、带起止行号的 `function_index.json` 与 `catalog.json`。
- **配置表与业务代码检索**：支持自然语言关键词目录检索（`query --catalog`）、全字段与函数索引查询（`query --index`）、单表条件过滤（`query --table`）、未反编译字节码常量搜索（`lua bc-grep`）、大型 Lua 文件按函数或行号切片（`lua extract-fn`）以及带行号和上下文的全文检索（`search`）。
- **跨表数据关联**：`xian query --link` 支持对嵌套字典与列表递归追踪外键，区分具备明确 ID/图标/奖励/消耗语义的引用（`semantic_reference`）与仅数值相等的候选匹配（`value_match`）。
- **版本差异研究**：支持后缀漂移自动配对与 `*_partN` 分片合表主键对比（`updates records`），消除分卷顺延导致的假删增；跨分片同主键数值冲突显式标记 `shard_conflict`；同时提供非配置业务代码差异对比（`updates logic-diff`）与综合更新报告（`updates report`）。
- **资源定位与防覆盖导出**：`assets locate` 解析 `assets_manifest.json` 按逻辑路径反查所属 `.unity3d` 包，支持贴图、Sprite、网格、Prefab 层级树（`hierarchy`）、序列化树（`typetree`）、CRI 音频与 USM 视频的无覆盖防冲突导出（`assets export`）。
- **通用数学、统计及数据分析工具**：提供结构化活动外键合并与奖励分桶解析（`events analyze`）、用户授权下的本机抓包切场与默认脱敏（`capture battles`）、秘境怪物分组气血统计与神通暴击筛选（`research mijing`）、带客户端系数读取的期望伤害估算（`research pvp`）及参数化刷怪时间步草图（`research sim-farm`），所有输出统一携带 `credibility` 证据分级与局限说明。
- **面向 AI Agent 的自主研究工作流**：9 个遵循开放标准的 `SKILL.md` 与 11 份通用领域技术参考手册（`skills/*/references/`），引导 AI Agent 先查本地证据、核对代码消费者、区分客观事实与估算假设。

---

## 2. 支持的 AI Agent 平台（18 个平台）

统一执行入口为 `xian` CLI（Windows 固定启动器位于 `%USERPROFILE%\.xian-skills\bin\xian.ps1` / `xian.cmd` / `xian`，兼容中文用户名、空格路径、PowerShell、CMD 与 Git Bash）。源码位于 `skills/` 的 9 个技能及全部 `references/` 参考文档支持分发到 **18 个主流国内外 AI 编程与桌面 Agent 平台**：

| 生态 / 厂商 | 平台 ID | 支持的产品形态 | 安装位置或接入产物 | 本机执行说明 |
| --- | --- | --- | --- | --- |
| 阿里 / Qoder | `qoder` / `qoder-cn` | Qoder 国际版 IDE & CLI / Qoder 国内版 IDE | 项目 `.qoder/skills/`；用户 `~/.qoder/skills/`（国际版）与 `~/.qoder-cn/skills/`（国内版） | 原生本机命令执行 |
| 阿里云 / Qwen | `lingma` / `qwen-code` | 通义灵码插件与客户端 / Qwen Code CLI | `.lingma/skills/`（灵码）、`.qwen/skills/`（Qwen Code CLI） | 原生本机命令执行 |
| 字节跳动 | `trae` / `trae-cn` | TRAE 国际版（含 SOLO、`trae-cli`）/ TRAE 国内版 | 项目 `.trae/skills/`；用户 `~/.trae/skills/`（国际版）与 `~/.trae-cn/skills/`（国内版） | 原生本机命令执行 |
| 字节跳动 | `doubao-work` | 豆包桌面端「工作模式」 | 生成单技能包 `dist/doubao-work/<skill>.zip` 及集合包 `dist/xian-skills-doubao-work.zip` | 需导入 ZIP 且任务选**本地电脑**模式 |
| 腾讯 | `codebuddy` / `workbuddy` | 腾讯云代码助手 CodeBuddy IDE & CLI / 腾讯 WorkBuddy 桌面 Agent | `.codebuddy/skills/` 与 `.workbuddy/skills/` 严格分离；同时生成 `dist/xian-skills-workbuddy.zip` | 原生本机命令执行 |
| 智谱 / 月之暗面 | `zcode` / `kimi-code` | 智谱 ZCode 桌面 ADE / Kimi Code CLI | `.zcode/skills/`、`~/.zcode/skills/`；`.kimi-code/skills/`、`~/.kimi-code/skills/`（支持 `KIMI_CODE_HOME`） | 原生本机命令执行（限本地客户端/CLI） |
| Google | `gemini-cli` / `antigravity` | Google Gemini CLI / Google Antigravity App & IDE & CLI | `.gemini/skills/`（Gemini CLI）；`.agents/skills/` 与 `~/.gemini/config/skills/`（Antigravity） | 原生本机命令执行 |
| OpenAI / Cursor / AWS | `codex` / `cursor` / `kiro` | OpenAI Codex / Cursor IDE & CLI / AWS Kiro IDE & CLI | `.agents/skills/`（Codex）、`.cursor/skills/`（Cursor）、`.kiro/skills/`（Kiro） | 原生本机命令执行 |
| Anthropic | `claude-code` / `claude-desktop` | Claude Code CLI & 本地 Code 页 / Claude Desktop Windows | `.claude/skills/`（Claude Code）；`dist/claude-desktop/<skill>.zip` + 本地只读 MCP（`xian mcp-serve`） | 完整 CLI 用 `claude-code`；Chat 可连本地只读 MCP |

> **说明**：GLM Coding Plan、火山方舟 Coding Plan 等属于模型 API 订阅服务，直接配置在上述宿主客户端（如 ZCode、TRAE、Claude Code、Cursor 等）中使用即可。路径优先级、环境变量覆盖与自动检测详见 [docs/platforms.md](docs/platforms.md)。`xian install` 输出中的 `invocation_verified` 默认为 `false`（目录复制或打包成功不代表已在全部客户端 UI 中逐一点测触发）。

---

## 3. 安装、升级与数据准备完整指南

### 推荐运行环境

- **操作系统**：Windows 10 / Windows 11（64 位，完整支持中文用户名与含空格路径）
- **Python**：Python 3.10 或更高版本（官方安装包：`https://www.python.org/downloads/windows/`，安装时勾选 `Add python.exe to PATH`）
- **安卓模拟器或客户端文件**：在模拟器中安装官方《一念逍遥》正式服或证道服并完成登录热更（只装一个渠道完全正常），或准备本机已有的 APK 安装包与外部 `files` 热更目录。

### 3.1 新用户首次安装

你可以把下面这段话直接发给本地 AI Agent 自动完成初始化，也可以在 PowerShell 中手动按序执行：

```text
请帮我在当前 Windows 电脑上从 https://github.com/nysalll/xian-skills.git 克隆 xian-skills 仓库，先阅读 README.md、docs/platforms.md、docs/emulators.md 和 docs/privacy.md，识别你当前所在的 AI 客户端平台 ID（可运行 xian platforms --detect 对照确认），然后运行 installers\windows\install.ps1 -Platform <当前平台ID> 完成虚拟环境、固定启动器与对应平台技能初始化（不要修改我的系统 PATH，未要求全局安装时不要加 -User），接着依次执行 xian doctor、xian emulators、xian init、xian verify 和 xian status，如实告诉我当前环境、模拟器和研究功能状态。未经我明确同意，不要执行任何带 --yes 的客户端同步、下载反编译器、抓包或进程探测。
```

手动安装命令：

```powershell
git clone https://github.com/nysalll/xian-skills.git
cd xian-skills

# 默认非侵入安装：创建 .venv、写入跨 Shell 启动器，并按已检测客户端安装项目级技能（可先加 -DryRun 预览）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 或指定平台安装到当前用户目录（供任意工作目录使用）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User -Platform cursor

# 检查环境、模拟器与状态（可选指定大容量数据盘保存后续快照与导表）
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe init --data-dir D:\xian-data
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
```

> **Claude Desktop（Chat 模式）可选配置**：运行 `.\.venv\Scripts\xian.exe mcp-config` 预览只读本地 MCP 配置，确认后运行 `.\.venv\Scripts\xian.exe mcp-config --write` 自动备份并合并配置，重启客户端后即可只读查询本地已有快照与配置表。

### 3.2 旧版本用户（`v0.1.x-alpha`）升级方法

升级流程默认**完全保留**你已有的 `%USERPROFILE%\.xian-skills\config.json`、历史客户端快照、`blobs/` 与个人研究目录，**不会删除任何用户数据**：

```powershell
cd xian-skills
git fetch --tags origin
git checkout v0.2.0-alpha.1

# 更新虚拟环境内 Python 包、重建 UTF-8 跨 Shell 启动器，并备份覆盖旧版技能文件
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Force

# 确认版本号已更新为 0.2.0a1
.\.venv\Scripts\xian.exe --version
.\.venv\Scripts\xian.exe doctor
```

### 3.3 Skill 更新方法（含新增 `references/` 手册）

`v0.2.0-alpha.1` 重建了全部 9 个 `SKILL.md` 工作流并新增 11 份 `references/` 领域参考文档，旧版用户**必须带 `-Force`（或 `--force`）更新技能副本**，否则安装器默认遇到已有旧文件会安全跳过：

```powershell
# 更新项目级技能（旧版自动备份至 %USERPROFILE%\.xian-skills\backup\ 并写入 manifest.jsonl）
.\.venv\Scripts\xian.exe install --project . --force

# 若之前安装过用户级全局技能（如 ~/.cursor/skills、~/.claude/skills、~/.qoder-cn/skills 等），同步加上 --user --force
.\.venv\Scripts\xian.exe install --user --platform auto --force

# 若使用 WorkBuddy / 豆包工作 / Claude Desktop 原生上传技能：
# 运行 install --force 后，前往 %USERPROFILE%\.xian-skills\dist\ 重新导入最新生成的 .zip 包并新开对话会话
```

### 3.4 外部工具配置方法

仓库不捆绑第三方二进制文件，按需配置：

```powershell
# 1. LuaJIT 反编译器（导表与源码分析必需）：先查看固定下载源与 SHA256，确认后加 --yes 自动下载校验并写入配置
.\.venv\Scripts\xian.exe tools decompiler
.\.venv\Scripts\xian.exe tools decompiler --install --yes

# 2. 若本机已有反编译器、特定 ADB、音频解码 vgmstream-cli 或视频转码 ffmpeg，可显式绑定路径
.\.venv\Scripts\xian.exe init --adb <adb.exe路径> --decompiler <反编译器路径> --vgmstream <vgmstream-cli.exe路径> --ffmpeg <ffmpeg.exe路径>
```

### 3.5 客户端数据准备方法

准备你自己安装的正式服（`official`）或证道服（`zhengdao`）完整双源数据（APK 底包 + 外部热更）：

```powershell
# 方式 A：从正在运行的安卓模拟器增量同步双源快照（需 --yes 授权；历史快照不可覆盖）
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe devices
.\.venv\Scripts\xian.exe client discover
.\.venv\Scripts\xian.exe client sync --channel official --yes

# 方式 B：直接从本机已有的热更 files 目录 + APK 安装包离线导入双源快照（无需连接模拟器）
.\.venv\Scripts\xian.exe client import-dir --channel official --src <外部files目录> --apk <base.apk或APK目录>

# 同步或导入后核验快照完整性（确认 complete: true，同时具备 apk_base 与 hotfix）
.\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest
```

### 3.6 研究数据集构建方法

有了客户端快照后，一键执行双位宽解包、增量反编译、配置导表与全量索引构建（首次全量构建约需 4–6 分钟，后续同快照或周更增量构建可命中本地反编译缓存）：

```powershell
# 构建最新正式服研究数据集（默认输出到 <data_dir>\lua\official\<snapshot>\ 并同步更新 indexes\official\）
.\.venv\Scripts\xian.exe lua build --channel official --snapshot latest

# 如安装了证道服并已同步快照，可同样构建证道服数据集
.\.venv\Scripts\xian.exe lua build --channel zhengdao --snapshot latest
```

### 3.7 首次研究任务示例

构建完成后，可在任意终端或让 AI Agent 直接调用固定启动器（如 PowerShell 下 `& "$env:USERPROFILE\.xian-skills\bin\xian.ps1"`）开展检索与对比：

```powershell
# 1. 在目录索引中按自然语言或中文名称检索配置表与条目
.\.venv\Scripts\xian.exe query --catalog "$env:USERPROFILE\.xian-skills\data\indexes\official" --q "引魔香"

# 2. 查某个字段出现在哪些配置表中，或追踪某个 ID 的跨表语义引用
.\.venv\Scripts\xian.exe query --index "$env:USERPROFILE\.xian-skills\data\indexes\official" --kind field --q skill_classify_type
.\.venv\Scripts\xian.exe query --link 97104 --catalog "$env:USERPROFILE\.xian-skills\data\indexes\official" --link-mode semantic

# 3. 搜索反编译业务代码并按函数名精准切片（避免整文件刷屏）
.\.venv\Scripts\xian.exe search --root "$env:USERPROFILE\.xian-skills\data\lua\official\<快照号>\src" --q "calc_crit" --context 2
.\.venv\Scripts\xian.exe lua extract-fn --file "$env:USERPROFILE\.xian-skills\data\lua\official\<快照号>\src\logic\combat_calc.lua" --func calc_crit

# 4. 结构化解析活动配置（外键合并与概率/保底数学说明），或按清单定位导出图标贴图
.\.venv\Scripts\xian.exe events analyze --tables "$env:USERPROFILE\.xian-skills\data\lua\official\<快照号>\tables" --limit 20 --output 活动概览.md
.\.venv\Scripts\xian.exe assets locate --q N757000 --channel official --export .\out_icons --kind texture

# 5. 对比同渠道前后两个版本导表（自动处理后缀漂移与 *_partN 分片合表）
.\.venv\Scripts\xian.exe updates records --left <旧版tables目录> --right <新版tables目录> --relation same-channel --output 版本配置差异.md
```

你也可以新开一个 AI Agent 会话直接用自然语言提问（更多示例见 [docs/alpha-test.md](docs/alpha-test.md) 和 [examples/questions.md](examples/questions.md)）：
- “请用本地已构建的正式服数据查一下低境界神通打高境界目标是否有压制衰减，标出具体配置表、代码位置和客户端证据边界。”
- “对比我本地两个版本的配置表，看看本周哪些表有实质记录新增或修改，注意不要把分片顺延当成删表。”

### 3.8 已有数据和缓存的兼容性说明

- **配置与快照完全兼容保留**：本地存储 `SCHEMA_VERSION = 1` 保持不变。升级不会删除或修改你已有的 `config.json`、`snapshots/`、`blobs/`、`captures/` 或 `research/` 目录。
- **强烈建议旧版用户补充双源快照并重新执行 `lua build`**：
  1. `v0.1.x-alpha` 时期提取的快照如果仅包含外部热更 `files/` 目录而缺少 APK 底包，`client inspect` 会如实标记为缺 `apk_base`（约数千基础脚本与底包资源仅存在于 APK 内）。建议连接模拟器重新执行一次 `xian client sync --channel <渠道> --yes` 获取完整双源快照（已有历史快照仍保留）。
  2. `v0.1.x-alpha` 旧版导表目录可能混入非 `config_lua` 脚本，且旧索引仅采样首行字段、不含函数行号与新版 `catalog`。升级后请对目标快照重新运行一次 `xian lua build --channel <渠道> --snapshot latest` 重建干净的配置表与全字段索引。
- **缓存按需清理**：若需清理旧版临时缓存（不影响快照、配置与已导出数据集），可运行 `.\.venv\Scripts\xian.exe cache clean --yes`。

完整 CLI 子命令、参数与退出码（`0` 成功、`1` 参数错误、`2` 缺环境/依赖、`3` 执行失败、`4` 需 `--yes` 授权或多设备待指定）详见 [docs/cli.md](docs/cli.md)。

---

## 4. 技能分工与隐私边界

### 技能列表

| 技能 | 作用 |
| --- | --- |
| `xian` | 总入口：路由专项技能，把结论分为“已确认事实、有证据支持的推断、待验证假设、当前无法判断” |
| `xian-setup` | 安装、升级、虚拟环境初始化、多平台技能分发与环境诊断 |
| `xian-client` | 客户端版本识别、APK+热更双源提取与不可覆盖快照管理 |
| `xian-lua` | Lua 双位宽解包、反编译、纯配置导表、字节码探针与多维索引检索 |
| `xian-capture` | 用户授权下的本机会话流量录制、ZM 协议解析、上行解码与切磋拆场脱敏 |
| `xian-assets` | `assets_manifest.json` 精准包定位与贴图、网格、层级树、音频、视频无覆盖导出 |
| `xian-research` | 证据分级机制研究、秘境分组统计与反解模型、期望伤害估算与独立脚本工作区 |
| `xian-events` | 活动配置表识别、奖励外键关联、期次拆分与概率数学模型分析 |
| `xian-updates` | 后缀漂移配对、`*_partN` 分片合表差异、非配置 Lua 逻辑 diff 与更新报告 |

### 数据目录与隐私边界

- `%USERPROFILE%\.xian-skills\config.json`：保存本机工具路径与默认模拟器配置。
- `%USERPROFILE%\.xian-skills\bin\`、`launcher.json`、`install.json`、`backup/`、`dist/`：固定启动器、安装元数据、旧技能备份与平台上传 ZIP 包。
- `%USERPROFILE%\.xian-skills\data\`（可通过 `XIAN_DATA` 或 `init --data-dir` 移至其他磁盘）：保存快照、`blobs/`、构建产物与本地抓包。
- **隐私提醒**：`xian` CLI 与本地只读 `xian mcp-serve` 均完全离线运行并默认掩码角色标识（MCP 严格禁止访问 `captures/`）；但当你使用云端大模型客户端对话时，发往模型的终端输出受对应 AI 客户端及模型服务商的隐私政策约束（详见 [docs/privacy.md](docs/privacy.md)）。

---

## 5. 当前 Alpha 版本（`v0.2.0-alpha.1`）的已知限制

本版本是研究能力重建后的首个公开 **Alpha（Pre-release）** 版本，以下真实限制请在使用前知悉：

1. **多品牌模拟器尚未逐台真实验证**：除历史 MuMu 12 验证记录外，雷电、夜神、蓝叠、逍遥、腾讯手游助手、应用宝电脑版及通用标准 ADB 适配目前仅通过代码实现与合成单元测试（`real_device_verified: false`），尚未在各品牌真实运行实例上逐台实测（详见 [docs/emulators.md](docs/emulators.md)）。
2. **第三方 AI 客户端尚未逐个进行 GUI 调用验证**：18 个目标 AI Agent 平台的目录分发、冲突备份、ZIP 打包与只读 MCP 已通过自动化测试，但尚未在全部 18 个客户端图形界面内逐一人工点测技能自动触发（`invocation_verified: false`）。
3. **独立 AI Agent 开放式研究能力尚待真实用户反馈**：虽然已补充 9 个标准工作流与 11 份通用技术参考手册，但不同模型在真实复杂问题上的自主检索深度、工具组合与防幻觉表现仍需通过公开 Alpha 收集真实玩家反馈，不声称已与作者原始工作区完全等效。
4. **部分研究模型属于实验性估算，不代表服务端真实规则**：`research pvp`（期望伤害连乘、二次攻防分段与 30% 保底）、`research mijing`（会抗与怪物物攻反解）、`research sim-farm`（纯参数时间步刷怪草图）以及 `events analyze` 中的保底抽数公式均为客户端系数换算或通用数学估算（输出标记 `experimental: true`），不能替代服务端真实战斗或抽奖结算逻辑。
5. **部分真实版本更新、抓包及资源处理场景仍待进一步验证**：跨大版本删文件清理、完整新旧双版非配置 Lua 逻辑 diff、不支持 `tcpdump -C` 设备的长时在线抓包轮转、以及配置 `vgmstream-cli` / `ffmpeg` 后的 CRI 音频与 USM 视频批量转码场景，仍需更多真实环境样本验证。
6. **同名脚本字节码冲突的“按文件大小择优”策略不保证对所有未来冲突永久成立**：针对部分客户端热更包中同一逻辑名同时存在小体积空壳与大体积正文的实测现象，当前 `lua build` 采用保留较大字节码并输出 `lua64_content_conflicts` 告警的处理方式；该策略不代表对未来所有异内容打包冲突都具有绝对正确性保证，遇到冲突告警时请结合反编译产物人工复核。
7. **游戏版本更新可能导致部分解析规则、字段结构或模型失效**：随着《一念逍遥》后续热更或大版本迭代，XOR 密钥/包结构、配置表字段命名、分片加载方式、ZM 协议下标（如技能命中或属性同步字段位置）及内置默认参考系数均可能发生变化。静态导表出于安全原则绝不执行不受信任的游戏 Lua 代码（动态表标记为 `runtime_generated`）。

---

## 6. 常见问题与诊断方法

遇到问题时，建议先依次运行以下只读诊断命令定位环节：

```powershell
.\.venv\Scripts\xian.exe --version
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe devices
.\.venv\Scripts\xian.exe status
.\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest
```

| 常见问题 | 原因与处理方法 |
| --- | --- |
| 提示找不到 `python` | 安装 Python 3.10+ 时勾选 `Add python.exe to PATH`，安装后重开终端 |
| 在仓库外运行 `xian` 提示找不到命令 | 使用固定启动器 `& "$env:USERPROFILE\.xian-skills\bin\xian.ps1"`（PS）或 `"%USERPROFILE%\.xian-skills\bin\xian.cmd"`（CMD），或运行 `install.ps1 -AddToPath` |
| 升级后 AI 仍按旧方式调用命令或缺少参考文档 | 重新执行 `.\.venv\Scripts\xian.exe install --project . --force`（全局安装过则加 `--user --force`）；ZIP 平台需重新导入 `dist\` 下新 ZIP 包并新开会话 |
| 国内版 Qoder / TRAE 未识别到用户级技能 | 国内版用户目录为 `~/.qoder-cn/skills` 与 `~/.trae-cn/skills`，请指定 `--platform qoder-cn` 或 `trae-cn` 安装 |
| 找不到 `adb` 或没有在线设备 | 启动模拟器并在设置中开启 ADB 调试（雷电开启“本地连接”、蓝叠 5 开启“Android 调试桥”），再运行 `xian devices` |
| 设备显示 `offline` | 多套不同版本 `adb.exe` 冲突所致；切勿强杀模拟器进程，关闭外部冲突 ADB 调用方或在模拟器内重开 ADB 开关 |
| 返回退出码 `4` 提示多台设备或需确认 | 多开实例在线时加 `--device 127.0.0.1:<端口>`（或 `xian init --device` 保存）；涉及同步/下载/抓包/清缓存的操作在确认后加 `--yes` |
| `client inspect` 显示 `complete: false` | 当前快照仅含局部文件或缺少 `apk_base`，请连接模拟器运行 `xian client sync --channel <渠道> --yes` 或在 `import-dir` 时补传 `--apk` |
| `lua build` 报未配置反编译器 | 运行 `xian tools decompiler --install --yes` 或用 `xian init --decompiler <路径>` 指定 |
| 部分导表 `entries=0`（`runtime_generated`） | 该表由客户端运行时代码动态拼装，工具出于安全不执行游戏 Lua 代码；请查询对应的 `*_partN` 分片表或查看 `src/` 下反编译代码 |

完整故障排查表详见 [docs/troubleshooting.md](docs/troubleshooting.md)。

---

## 7. Alpha 测试与问题反馈提交方式

欢迎真实玩家在自己的电脑与常用 AI 客户端上试用 `v0.2.0-alpha.1` 并提交反馈：

1. **按试用指南自测**：阅读 [docs/alpha-test.md](docs/alpha-test.md)，包含完整的首次试用步骤、7 道开放式 AI 研究验证题及文本反馈表。
2. **通过 GitHub Issues 提交结构化反馈**：前往仓库 Issues 页面，根据问题类型选择对应模板提交：
   - **安装与环境问题**：Python / `.venv`、启动器、模拟器发现、ADB 连接、18 平台技能安装或 MCP 配置异常。
   - **数据提取与解析问题**：`client sync/import-dir`、`lua build` 反编译/导表、分片版本对比、活动解析或资源定位导出异常。
   - **AI 研究能力与结果正确性问题**：AI Agent 未正确调用工具、配置字段解读偏差、跨表关联错误或将实验估算当成服务端定论。
   - **功能建议**：通用工具链、检索体验或平台兼容改进建议。
3. **安全与隐私红线（严禁上传）**：提交 Issue 或粘贴日志前，**严禁公开上传个人账号信息、未脱敏的角色 RID / 昵称、完整游戏客户端文件（APK / AssetBundle / 全量导表）或私有会话抓包（`.pcap` / `cap.jsonl`）**，并注意抹去终端报错中的本机个人用户名路径。

---

## 8. 项目文档索引

- [Alpha 玩家试用与反馈指南](docs/alpha-test.md)
- [首次使用快速指引](docs/first-run.md)
- [安卓模拟器与标准 ADB 兼容手册](docs/emulators.md)
- [AI Agent 平台适配手册（18 平台）](docs/platforms.md)
- [CLI 命令参考](docs/cli.md)
- [自然语言提问示例](examples/questions.md)
- [隐私与安全边界](docs/privacy.md)
- [故障排查](docs/troubleshooting.md)
- [测试说明](docs/testing.md)
- [项目架构](docs/architecture.md)
- [许可证与外部组件说明](docs/licenses.md)

English overview: [README.en.md](README.en.md).
