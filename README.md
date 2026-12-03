# xian-skills

面向《一念逍遥》玩家的本机游戏数据研究工具与跨平台 AI Agent 技能集（当前版本：`0.1.2` / `v0.1.2-alpha`）。

`xian-skills` 在玩家自己的 Windows 电脑上运行：连接本机主流安卓模拟器（如 MuMu 12、雷电、夜神、蓝叠、逍遥、腾讯手游助手/应用宝电脑版）或标准 ADB 设备，识别自己安装的正式服或证道服客户端、提取与增量管理快照、解密并导出配置表、检索道具与神通数值、对比版本差异、拆解活动奖励与消耗、导出贴图/模型/音频/视频，并在用户授权后录制本机会话流量辅助秘境与切磋机制研究。

本仓库不包含游戏客户端、账号凭据、会话抓包或未授权的第三方二进制工具，`xian` 工具链本身也不会向任何外部服务器上传玩家数据。

当前是 **Alpha**。已用一份正式服和一份证道服客户端跑通过双源解包、反编译和导表。伤害估算、会抗反解、保底抽数和刷怪草图是实验计算，输出里的 `experimental` 为真时不要写成服务器结果。尚未在全部模拟器品牌和全部 AI 客户端界面里实测。给其他玩家试用的步骤和反馈表在 [docs/alpha-test.md](docs/alpha-test.md)。

---

## 1. 可以完成哪些研究任务

- **客户端双源同步与快照完整性校验**：支持 MuMu（12 / X / 6）、雷电（3 / 4 / 9 / 14）、夜神（32 / 64 位）、蓝叠（4 / 5 / Hyper-V 国际版与国内版）、逍遥（MEmu）、腾讯手游助手（GameLoop）、应用宝电脑版及通用标准 ADB 设备（详见 [docs/emulators.md](docs/emulators.md)），自动识别正式服（`com.leiting.xian`）与证道服（`com.leiting.m71`），自动合并 APK 底包（`assets/`）与外部热更目录（`files/`），按内容寻址保存不可覆盖快照并提供 `client inspect` 完整性校验。
- **Lua 双位宽标准管线与代码探针**：通过 `xian lua build` 一键执行“`Lua64` 全量 + `Lua32` 独有分片差集补全”、增量反编译缓存、仅导 `config_lua` 配置表与全字段/行号索引；提供未反编译字节码搜索（`bc-grep`）、大文件函数切片（`extract-fn`）、带行号与内嵌换行切分的全文搜索（`search`）及跨表引用追踪（`query --link`）。
- **版本更新与跨渠道对比**：配对导出文件名后缀，并把 `*_partN` 合成一张表再比主键，避免分卷平移被看成整表删增。同一主键在多个分片里值不一致时会标成冲突，而不是给一个干净的净变更。`updates logic-diff` 比较 `managers/`、`window/` 等非配置 Lua。
- **活动与礼包配置**：合并 `reward_part*` 与道具名，按期次分开，区分正式排期和 `*_no_public`，并把奖励分成固定、权重、自选和分段。保底数字是数学模型，不是某期活动已经被证明的服务器规则。限时礼包看 `time_gift_pack` 里实际写的字段。
- **清单精准定位与无覆盖资源导出**：通过 `assets locate` 解析 `assets_manifest.json` 精准定位 `.unity3d` 包，支持贴图、Sprite、网格、Prefab 层级树（`hierarchy`）、序列化树（`typetree`）、CRI 音频与 USM 视频无覆盖导出。
- **本机抓包与研究计算**：用户明确同意后才录流量。`capture battles` 按帧里的下标切场并脱敏。`research mijing` 统计分组气血和神通暴击，会抗与物攻是反解模型。`research sim-farm` 只按传入参数做时间步草图。`research pvp` 用配置里的系数和技能字段组装一个期望伤害模型，不代替服务器结算。输出里的 `credibility` 写了哪些是计数、哪些是假设。

---

## 2. 支持的 AI Agent 平台（18 个平台）

统一执行入口为 `xian` CLI（Windows 固定启动器位于 `%USERPROFILE%\.xian-skills\bin\xian.ps1` / `xian.cmd` / `xian`，原生兼容中文用户名、空格路径、PowerShell、CMD 与 Git Bash）。源码位于 `skills/` 的 9 个标准技能支持分发到 **18 个主流国内外 AI 编程与桌面 Agent 平台**：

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

> **说明**：GLM Coding Plan、火山方舟 Coding Plan 等属于模型 API 订阅服务，直接配置在上述宿主客户端（如 ZCode、TRAE、Claude Code、Cursor 等）中使用，无需单独平台目录。完整路径优先级、环境变量覆盖、自动检测与排障详见 [docs/platforms.md](docs/platforms.md)。`xian install` 输出中的 `invocation_verified` 默认为 `false`（文件安装成功不冒充客户端 UI 实测通过）。

---

## 3. 让 AI 从 GitHub 自动安装（推荐）

你可以直接把下面这段话复制给你的任意本地 AI Agent（如 Qoder、TRAE、通义灵码、CodeBuddy、WorkBuddy、ZCode、Cursor、Claude Code、Codex、Gemini CLI、Antigravity、Kimi Code、Kiro 等）：

```text
请帮我在当前 Windows 电脑上从 https://github.com/nysalll/xian-skills.git 克隆 xian-skills 仓库，先阅读 README.md、docs/platforms.md、docs/emulators.md 和 docs/privacy.md，识别你当前所在的 AI 客户端平台 ID（可通过运行 xian platforms --detect 对照确认），然后运行 installers\windows\install.ps1 -Platform <当前平台ID> 完成虚拟环境、固定启动器与对应平台技能初始化（不要修改我的系统 PATH，未要求全局安装时不要加 -User），接着依次执行 xian doctor、xian emulators、xian init、xian verify 和 xian status，最后用通俗的话告诉我当前电脑、安卓模拟器、正式服/证道服客户端以及各项研究功能的状态。检查环境、读取版本和运行测试不算授权同意；未经我明确同意，不要执行任何带 --yes 的整包同步、下载反编译器、抓包或进程探测。
```

### 给 Agent 的标准安装顺序

当你在用户的 Windows 电脑上执行安装时，请按顺序执行，不要跳过检查：

1. 阅读本文件、`docs/platforms.md` 和 `docs/privacy.md`。
2. 运行 Windows 安装脚本（默认非侵入：仅创建仓库 `.venv`、生成 `%USERPROFILE%\.xian-skills\bin\` 跨 Shell 启动器，并按 `--platform auto` 向本机已检测到的客户端或共享 `.agents/skills/` 安装项目级技能；也可先加 `-DryRun` 预览）：

```powershell
# 默认自动检测安装（项目级）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 或显式指定当前宿主平台（例如 qoder-cn / trae-cn / codebuddy / cursor / claude-code 等）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform qoder-cn
```

仅当用户明确要求把技能安装到本机用户目录（供所有项目共享）时，再加 `-User`（如已有同名技能且内容不同会默认跳过；仅在用户要求覆盖时加 `-Force`，旧目录会自动备份到 `%USERPROFILE%\.xian-skills\backup\` 并记录 `manifest.jsonl`）：

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User -Platform qoder-cn
```

3. 检查环境、初始化配置并查看功能状态：

```powershell
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe init
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
```

4. **如果用户使用 Claude Desktop（Chat 模式）**：可运行 `.\.venv\Scripts\xian.exe mcp-config` 预览本地安全只读 MCP 配置，用户同意后再执行 `.\.venv\Scripts\xian.exe mcp-config --write` 自动备份并合并配置（重启 Claude Desktop 后即可直接查询本地已有快照与配置表）。
5. 根据 `xian status` 的输出如实告知用户：哪些功能是 `verified`（真机已验证）或 `basic_tested`（合成测试通过），哪些是 `ready`、`missing_deps` 或 `unverified`。
6. 涉及客户端提取/同步（`client pull/sync`）、下载反编译器（`tools decompiler --install`）、抓包（`capture start`）、动态探测（`runtime probe`）和清理缓存（`cache clean`）的操作，必须先向用户说明影响，获得确认后再加 `--yes`（未加 `--yes` 时退出码为 `4`）。

---

## 4. 推荐环境与手动使用指南

### 推荐环境

- **操作系统**：Windows 10 / Windows 11（64 位，完整支持中文用户名与含空格目录）
- **安卓模拟器 / ADB 设备**：历史真机验证基准为 **MuMu 模拟器 12**；同时已在代码层与合成测试中适配 **雷电模拟器（3/4/9/14）**、**夜神模拟器（32/64 位）**、**蓝叠模拟器（4/5/Hyper-V 国际版与国内版）**、**逍遥模拟器（MEmu）**、**腾讯手游助手（GameLoop）**、**应用宝电脑版（5.10.56+）**、**Android Studio AVD** 及**通用标准 ADB 设备**（支持矩阵与各模拟器开启 ADB 说明见 [docs/emulators.md](docs/emulators.md)；从官方渠道安装《一念逍遥》正式服或证道服并完成热更新，只装正式服完全不影响使用）
- **Python**：Python 3.10 或更高版本（官方安装包：`https://www.python.org/downloads/windows/`，安装时勾选 `Add python.exe to PATH`）

### 检查 ADB、平台检测与客户端状态

```powershell
# 1. 创建虚拟环境、安装依赖（msgpack、pycryptodome、UnityPy）并生成跨 Shell 启动器
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 2. 查看本机已检测到的 AI Agent 平台及模拟器安装/多开实例
.\.venv\Scripts\xian.exe platforms --detect
.\.venv\Scripts\xian.exe emulators

# 3. 检查 Python、依赖包、ADB 与在线模拟器实例关联
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe devices

# 4. 识别已安装的正式服 (com.leiting.xian) 与证道服 (com.leiting.m71) 及当前版本号
.\.venv\Scripts\xian.exe client discover
.\.venv\Scripts\xian.exe client version

# 5. 运行合成自检与设备版本校验，并查看当前可用功能列表
.\.venv\Scripts\xian.exe verify --device-check
.\.venv\Scripts\xian.exe status
```

> 在任意工作目录或 AI Agent 终端中，无需激活虚拟环境，可直接调用固定启动器：
> - **PowerShell**：`& "$env:USERPROFILE\.xian-skills\bin\xian.ps1" status`
> - **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" status`
> - **Git Bash**：`"$HOME/.xian-skills/bin/xian" status`

### 常用命令示例

```powershell
# 先只拉取 version.txt（小范围提取，需 --yes）
.\.venv\Scripts\xian.exe client pull --channel official --include version.txt --yes

# 增量同步完整双源客户端快照（APK 底包 + 外部热更，需 --yes，旧快照不会覆盖）并校验完整性
.\.venv\Scripts\xian.exe client sync --channel official --yes
.\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest

# 安装反编译器并一键执行标准双位宽构建（Lua64 + Lua32 独有差集、增量反编译、仅导 config_lua 与建全字段索引）
.\.venv\Scripts\xian.exe tools decompiler --install --yes
.\.venv\Scripts\xian.exe lua build --channel official --snapshot latest

# 多维配置查询、字节码探针、函数精准切片与跨表关联
.\.venv\Scripts\xian.exe query --catalog <索引目录> --q "本命铸宝词条对小世界和仙术生不生效？"
.\.venv\Scripts\xian.exe query --index <索引目录> --kind field --q trigger_buff_id
.\.venv\Scripts\xian.exe lua bc-grep --root <字节码目录> --q ashram_absorb_rate
.\.venv\Scripts\xian.exe lua extract-fn --file <Lua源码文件> --func get_skill_desc
.\.venv\Scripts\xian.exe search --root <导表或源码目录> --q "引魔香" --context 2
.\.venv\Scripts\xian.exe query --table <某表.json> --field quality --op eq --value purple
.\.venv\Scripts\xian.exe query --link 97104 --tables-dir <导表目录> --link-mode semantic

# 活动外键拆解、分片合表版本对比、非配置 Lua 逻辑 diff 与图标精准定位导出
.\.venv\Scripts\xian.exe events analyze --tables <导表目录> --output 活动分析.md
.\.venv\Scripts\xian.exe updates records --left <旧版导表> --right <新版导表> --relation same-channel --output 配置差异.md
.\.venv\Scripts\xian.exe updates logic-diff --left <旧版源码> --right <新版源码> --output 逻辑差异.md
.\.venv\Scripts\xian.exe assets locate --q N757000 --channel official --export .\out_icons --kind texture
```

### 查询入口与跨表关联说明

| 查询场景 | 推荐命令 | 说明 |
| --- | --- | --- |
| 中文名称检索 | `xian query --catalog <索引> --q "<中文名>"` | 在单渠道目录索引中匹配 `name`/`title`/`skill_name`/`show_name` 及相关表 |
| 英文字段名分布 | `xian query --index <索引> --kind field --q <字段名>` | 查找哪些配置表包含指定字段（如 `attack`） |
| 英文记录 key / 定义搜索 | `xian search --root <目录> --q <英文key>` | 在导表 JSON 或反编译 Lua 源码中全文检索常量或 key（如 `attack_grow_rate`） |
| 单表条件筛选 | `xian query --table <表.json> --field <字段> --op <操作符> --value <值>` | 支持字典表与顶层数组表的字段筛选 |
| 跨表 ID 引用追踪 | `xian query --link <ID> --tables-dir <导表目录> [--link-mode all\|semantic]` | 递归扫描 `dict` 与 `list`，区分 `semantic_reference`（主键或明确 ID/图标/奖励/消耗语义引用）与 `value_match`（仅数值相等的候选关联） |

完整命令与参数说明见 [docs/cli.md](docs/cli.md)。退出码约定：`0` 成功，`1` 参数或输入错误，`2` 环境或依赖缺失，`3` 执行失败，`4` 需要用户确认（`--yes`）。

---

## 5. 如何使用自然语言开展研究

安装完成后，你可以直接用自然语言对 AI Agent 提问（更多示例见 [examples/questions.md](examples/questions.md)）：

- “帮我检查当前电脑上的安卓模拟器和已经安装的一念逍遥，告诉我现在哪些研究功能可以直接用。”
- “读取正式服和证道服的当前版本号；如果没装证道服就只看正式服。”
- “在正式服配置索引里查一下‘青铜丹房’和关联表记录，并标明数据版本与客户端配置边界。”
- “对比正式服和证道服的配置表，生成一份横向差异报告，重点看神通和活动表。”
- “拆解当前配置里的活动奖励和兑换消耗，把确定数量和概率/限购分开列出来。”
- “用客户端系数估算命中 50 万、闪避 40 万、会心 90 万、会抗 70 万时的命中率和会心率，并说明哪些部分还需要实战样本。”

### 技能分工

| 技能 | 作用 |
| --- | --- |
| `xian` | 总入口：路由专项技能，把结论分为“已确认事实、有证据支持的推断、待验证假设、当前无法判断” |
| `xian-setup` | 安装、虚拟环境初始化与环境检查 |
| `xian-client` | 客户端版本识别、文件提取与增量快照管理 |
| `xian-lua` | Lua AssetBundle 解密、反编译、配置导表与索引查询 |
| `xian-capture` | 本机会话流量录制、ZM 协议解析与上行解码 |
| `xian-assets` | 贴图、模型网格、音频、视频资源导出 |
| `xian-research` | 秘境反推、PVP 换算、神通/功法研究与独立脚本工作区 |
| `xian-events` | 活动配置表识别、奖励与消耗汇总 |
| `xian-updates` | 快照或配置表对比、版本更新与跨渠道差异报告 |

---

## 6. 数据目录、隐私边界与外部依赖

### 用户数据默认位置与作用域分离

应用管理目录（`XIAN_HOME`）默认位于仓库外部的 `%USERPROFILE%\.xian-skills\`，更新或重新克隆代码仓库不会影响已有数据：

- `%USERPROFILE%\.xian-skills\config.json`：保存 `adb_path`、`device`、`emulator_type`、`emulator_path`、`emulator_instance`、`decompiler_path`、`vgmstream_path`、`ffmpeg_path` 等本机配置。
- `%USERPROFILE%\.xian-skills\bin\`、`launcher.json`、`install.json`、`backup/`、`dist/`：跨 Shell 固定启动器、安装元数据、冲突备份清单与平台上传 ZIP 包（始终绑定 `XIAN_HOME`，即使将 `XIAN_DATA` 指向另一块硬盘也不会错位）。
- `%USERPROFILE%\.xian-skills\data\`（可通过 `XIAN_DATA` 或 `init --data-dir` 单独指定到大容量数据盘）：保存正式服/证道服不可覆盖快照、内容寻址 `blobs/`、配置索引、本地抓包与研究笔记。`xian cache clean --yes` 仅清理可再生的 `cache/` 目录。
- **隐私边界提醒**：`xian-skills` 本地 CLI 与 `xian mcp-serve` 本身均在本地离线处理且自动脱敏敏感令牌（`captures/` 更对 MCP 完全隔离不可读）；但当你通过各类 AI 客户端把命令输出发给云端大模型推理时，模型上下文传输受你所选 AI 客户端及服务商自身的隐私条款约束（详见 [docs/privacy.md](docs/privacy.md)）。

### 额外权限与外部工具说明

| 组件 / 权限 | 用途 | 获取与配置方式 |
| --- | --- | --- |
| Python 3.10+ | 运行 `xian` CLI | 用户从 Python 官网安装，仓库不内置 |
| `msgpack`、`pycryptodome`、`UnityPy` | 协议解析、上行解密、AssetBundle 读取 | `install.ps1` 或 `xian init --yes` 自动装入 `.venv` |
| Android `adb` | 连接模拟器/设备、读取版本与拉取客户端 | 已有运行中的 ADB Server 时强制复用（绝不强杀或覆盖模拟器自带 `adb`）；无运行服务时按模拟器或中立 SDK `platform-tools` 选择；设备 `offline` 时不自动换另一套 `adb.exe` |
| LuaJIT 反编译器 | 将解密后的 LuaJIT 字节码反编译为 `.lua` 源码 | 不随仓库分发。用户同意后执行 `xian tools decompiler --install --yes`，只下载 marsinator358 的 `Mar_24_2024` Windows 文件并核对 SHA256 |
| `vgmstream-cli` | 解码 `.acb` 音频 bank 为 `.wav` | 仓库不内置；用户自备后将路径写入 `vgmstream_path` |
| `ffmpeg` | 将 USM 拆出的 `.ivf` 视频转码为 `.mp4` | 仓库不内置；放入系统 PATH 或写入 `ffmpeg_path`（无 `ffmpeg` 时保留 `.ivf`） |
| 模拟器 `root` + `tcpdump` | `xian capture start --yes` 本机抓包 | 需模拟器开启 root 且系统内含 `/system/bin/tcpdump`；无 root 时抓包不可用，不影响本地配置与资源分析 |
| `frida` + `frida-server` | `xian runtime probe --pid <PID> --yes` | 可选；仅用于查看已加载模块名与少量导出符号是否存在 |

---

## 7. 当前 Alpha 版本（`v0.1.2-alpha`）的真实限制

- **客户端配置不等于服务器最终结算**：配置表中的系数、奖励和活动规则仅代表客户端本地数据；未下发的服务器随机过程、实时个人限购与最终伤害结算无法单凭配置表确认。
- **静态配置导表的数据完整性边界**：反编译成功不等于所有表都能靠静态字面量完整提取。部分配置表在客户端中通过运行时逻辑或 `rerequire("..._partN")` 分片延迟加载动态生成（导出时标记为 `data_status: "runtime_generated"`，顶层 `entries` 为 `0`），另有空表（`data_status: "empty"`）及非表逻辑脚本（导表阶段按预期跳过）。为保证安全，工具不会执行不受信任的游戏 Lua 代码来生成动态表，研究时应继续查询对应的 `*_partN` 分片表或结合反编译源码核对。
- **跨表关联中的数值相等不等同于确认引用**：`xian query --link` 会将明确具有 ID/图标/奖励/消耗语义的匹配标记为 `semantic_reference`，将仅数值相等但语义未明的匹配标记为 `value_match`（候选关联），避免把巧合相同的数值直接当成真实关联。
- **多模拟器真机验证状态**：MuMu 12 的 `real_device_verified: true` 只保留改造前的历史真机记录，本次重构后的发现和多实例路径没有重新实机验证。雷电、夜神、蓝叠、逍遥、腾讯手游助手、应用宝电脑版及通用标准 ADB 适配已完成代码实现与隔离合成测试（`real_device_verified: false`），尚未在真实运行实例上逐一实测（详见 [docs/emulators.md](docs/emulators.md)）。
- **平台对话触发验证状态**：18 个目标 AI Agent 平台的目录规范安装、共享去重、ZIP 打包与本地只读 MCP 均已通过自动化测试，但复制文件或生成上传包不等于已在全部 18 个客户端 UI 界面中逐一人工点测自动触发（`invocation_verified: false`）。
- **源码仓库技能目录依赖**：`skills/` 目录保存在源码仓库根部，建议基于克隆的仓库目录使用 `install.ps1` 或 `xian install`（若在仓库外执行 `xian install`，请加 `--source <仓库路径>\skills`）。
- **需单独授权或外部依赖的功能**：开启 `adb root` 后的在线抓包录制、真实会话上行解码、MP4 视频转码（需安装 `ffmpeg`）、CRI 音频解码（需配置 `vgmstream`）及 `frida` 运行时探测，均需用户按需准备外部工具并显式授权（`--yes`）。

---

## 8. 常见故障及修复方法

| 常见问题 | 原因与修复方法 |
| --- | --- |
| 提示找不到 `python` | 安装 Python 3.10+ 时勾选 `Add python.exe to PATH`，安装后重新打开终端 |
| 在项目外直接敲 `xian` 找不到命令 | 调用固定启动器 `& "$env:USERPROFILE\.xian-skills\bin\xian.ps1"`（PS）或 `"%USERPROFILE%\.xian-skills\bin\xian.cmd"`（CMD），或运行 `install.ps1 -AddToPath` |
| 国内版 Qoder / TRAE 没识别到全局技能 | 国内版用户目录为 `~/.qoder-cn/skills` 与 `~/.trae-cn/skills`，请用 `--platform qoder-cn` 或 `trae-cn` 安装 |
| `xian init --yes` 拒绝安装依赖 | 当前未处于虚拟环境；请先运行 `installers\windows\install.ps1` |
| 找不到 `adb` 或没有在线设备 | 先启动你的安卓模拟器并在模拟器设置中开启 ADB 调试，运行 `.\.venv\Scripts\xian.exe doctor` 或 `xian emulators`；也可通过 `xian init --adb <路径> --device 127.0.0.1:<端口>` 指定 |
| 退出码 `4` 提示有多台在线设备 | 多开或多款模拟器同时在线时不会偏袒特定品牌；按提示列出的序列号与实例名加上 `--device 127.0.0.1:<端口>`，或运行 `xian init --device 127.0.0.1:<端口>` 保存默认设备 |
| 游戏已安装但数据目录不可读 | 先在模拟器内打开游戏、登录并完成热更新，使外部数据目录生成 |
| 只装了正式服、没装证道服 | 属于正常情况，未安装的渠道会标记为未安装，不会导致正式服命令失败 |
| `lua decompile` 报未配置反编译器 | 执行 `xian tools decompiler --install --yes` 或在 `config.json` 中设置 `decompiler_path` |
| 抓包启动失败 | 确认已在模拟器设置中开启 root 权限、设备内存在 `/system/bin/tcpdump`，且命令带有 `--yes` |
| 技能未在 Agent 中生效 | 参考 [docs/platforms.md](docs/platforms.md)；WorkBuddy、豆包工作与 Claude Desktop 原生技能需导入 `dist\` 下对应的 `.zip` 包并新开会话 |

更多排查说明见 [docs/troubleshooting.md](docs/troubleshooting.md)。

---

## 9. 项目文档索引

- [首次使用指南](docs/first-run.md)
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
