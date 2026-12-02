# AI Agent 平台适配手册（18 平台权威规范）

`xian-skills` 采用**统一 CLI 执行层 + 多平台标准 Agent Skills 分发层**架构：
- **唯一技能真源**：仓库内 `skills/<name>/SKILL.md`（共 9 个技能，遵循 [Agent Skills 开放标准](https://agentskills.io/specification)）。
- **单一权威注册表**：`src/xian_skills/install/registry.py`（`PLATFORM_SPECS`），集中管理全部 18 个目标平台的路径、优先级、ZIP 布局、环境变量覆盖与轻量客户端检测规则。
- **跨 Shell 固定启动器**：Windows 上统一生成 `%USERPROFILE%\.xian-skills\bin\xian.ps1`（PowerShell）、`bin\xian.cmd`（CMD）与 `bin/xian`（Git Bash / POSIX），无需用户修改系统 `PATH` 或手改 `SKILL.md`。

> **真实验证边界声明**：`xian install` 输出中的 `invocation_verified` 固定为 `false`。文件复制成功或上传 ZIP 生成成功仅代表**分发产物已就位**，不代表已在玩家本机各个客户端 UI 对话框内逐一完成自动触发验证。关于历史真机验证记录，请见下文各平台状态列。

---

## 1. 快速安装与平台选择策略

```powershell
# 1) 预览安装计划（零副作用，不创建或修改任何文件）
.\.venv\Scripts\xian.exe install --platform auto --project . --user --dry-run

# 2) 查看全部 18 个平台及本机客户端轻量检测结果
.\.venv\Scripts\xian.exe platforms --detect

# 3) 默认非侵入安装（推荐：仅向已检测到的客户端或共享 .agents/skills/ 安装项目级技能）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 4) 指定平台安装到用户全局目录（例如同时安装 Qoder 国内版、TRAE 国内版与 Claude Code）
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User -Platform qoder-cn,trae-cn,claude-code

# 5) 显式全量分发（向全部 16 个目录型平台写入目录，并为 WorkBuddy / 豆包工作 / Claude Desktop 生成全部上传 ZIP）
.\.venv\Scripts\xian.exe install --platform all --project . --user
```

### 非侵入安装、共享路径去重与备份机制

1. **默认非侵入（`--platform auto`）**：不会在干净的用户主目录下凭空创建十几个未安装客户端的隐藏点目录；仅对 `detect_platform` 命中真实客户端安装证据的平台写入（若未检测到特定客户端，仅写入开放标准共享目录 `.agents/skills/`）。只有显式传入 `--platform <id>` 或 `--platform all` 时才强制写入对应目录。
2. **共享物理路径去重**：当一次安装选择了共享同一物理路径的多个平台（例如项目级同时安装 `qoder,qoder-cn` 共享 `.qoder/skills/`，或 `trae,trae-cn` 共享 `.trae/skills/`，或 `codex,antigravity` 共享 `.agents/skills/`），安装器会先对目标路径执行大小写与祖先链接归一化，**每个物理目录仅执行一次复制与一次备份**，并在报告的 `deduplicated_targets` 中完整记录关联平台。
3. **冲突保护与可追溯备份**：目标目录已存在同名技能且内容不同时默认跳过（`skipped-existing`）；显式传入 `--force`（或 `-Force`）时先备份至 `<XIAN_HOME>/backup/<timestamp>_<platform>_<scope>_<skill>/`，并追加记录到 `<XIAN_HOME>/backup/manifest.jsonl`。安装器绝不触碰非本项目的第三方技能目录。

---

## 2. 18 平台完整规范总表（调查核实日期：2026-12-03）

| 生态 / 厂商 | 平台 ID（别名） | 产品形态与适用模式 | 项目级首选路径 | 用户级首选路径 | 兼容共享 / 历史路径与优先级 | 本机 CLI 执行能力 |
| --- | --- | --- | --- | --- | --- | --- |
| 阿里 / Qoder | `qoder` (`qoder-intl`, `qoder-cli`) | Qoder 国际版 IDE & `qodercli` | `.qoder/skills/` | `~/.qoder/skills/` | 兼容 `.agents/skills/`、`~/.agents/skills/` | `native-local` |
| 阿里 / Qoder | `qoder-cn` (`qoder_cn`) | Qoder 国内版桌面 IDE | `.qoder/skills/` | `~/.qoder-cn/skills/` | 兼容 `.agents/skills/`；用户目录与国际版隔离 | `native-local` |
| 阿里云 | `lingma` (`tongyi-lingma`) | 通义灵码 IDE 插件（VS Code / JetBrains）及存量客户端 | `.lingma/skills/` | `~/.lingma/skills/` | 新独立客户端演进至 Qoder 国内版，插件版仍用 `.lingma/skills/` | `native-local` |
| 阿里 Qwen | `qwen-code` (`qwencode`, `qwen`) | Qwen Code CLI 终端 Agent | `.qwen/skills/` | `~/.qwen/skills/` | `.qwen/skills/` 优先级高于 `.agents/skills/` | `native-local` |
| 字节跳动 | `trae` (`trae-intl`, `trae-cli`, `trae-solo`) | TRAE 国际版 IDE / SOLO / `trae-cli` | `.trae/skills/` | `~/.trae/skills/` | 兼容 `.agents/skills/` | `native-local` |
| 字节跳动 | `trae-cn` (`trae_cn`) | TRAE 国内版桌面 IDE | `.trae/skills/` | `~/.trae-cn/skills/` | 兼容 `.agents/skills/`；用户目录为 `%USERPROFILE%\.trae-cn\skills\` | `native-local` |
| 字节跳动 | `doubao-work` (`doubao`) | 豆包桌面端「工作模式 -> 本地电脑」 | 无扫描目录（ZIP 导入） | 无扫描目录（ZIP 导入） | 生成集合包 `dist/xian-skills-doubao-work.zip` 与单技能包 `dist/doubao-work/<skill>.zip` | `conditional-local` |
| 腾讯云 | `codebuddy` (`codebuddy-cn`, `codebuddy-cli`, `tencent-codebuddy`) | 腾讯云代码助手 CodeBuddy IDE / 插件 / CLI | `.codebuddy/skills/` | `~/.codebuddy/skills/` | 与办公型 WorkBuddy 严格独立，互不混写 | `native-local` |
| 腾讯 | `workbuddy` (`tencent-workbuddy`) | 腾讯 WorkBuddy 桌面 Agent | `.workbuddy/skills/` | `~/.workbuddy/skills/` | 同时生成 `dist/xian-skills-workbuddy.zip`（顶层 `<skill>/SKILL.md`） | `native-local` |
| 智谱 AI | `zcode` (`zhipu-zcode`, `glm-zcode`) | ZCode 桌面轻量 Agentic IDE | `.zcode/skills/` | `~/.zcode/skills/` | 同时兼容 `.agents/skills/`、`.claude/skills/`、`.codex/skills/` | `native-local` |
| 月之暗面 | `kimi-code` (`kimi`, `kimi-cli`) | Kimi Code CLI（仅终端 CLI，不含网页版） | `.kimi-code/skills/` | `~/.kimi-code/skills/` | 支持 `KIMI_CODE_HOME`；同时扫描 `.agents/skills/`、`.kimi/skills/`、`.claude/skills/` | `native-local` |
| Google | `gemini-cli` (`gemini`) | Google Gemini CLI 终端 Agent | `.gemini/skills/` | `~/.gemini/skills/` | 支持 `GEMINI_CLI_HOME`；注意同级 `.agents/skills/` 优先级**高于** `.gemini/skills/` | `native-local` |
| Google | `antigravity` (`google-antigravity`, `agy`) | Google Antigravity App / IDE / `agy` CLI | `.agents/skills/` | `~/.gemini/config/skills/` | 旧版 `.agent/skills/`、`~/.gemini/antigravity/skills/` 仅作历史兼容检测 | `native-local` |
| OpenAI | `codex` (`openai-codex`, `codex-cli`) | Codex CLI / Desktop App / IDE 扩展 | `.agents/skills/` | `~/.agents/skills/` | 支持 `CODEX_HOME`；`~/.codex/skills/` 记为旧版兼容目录 | `native-local` |
| Anthropic | `claude-code` (`claude`) | Claude Code CLI / IDE 扩展 / Desktop 本地 Code 页 | `.claude/skills/` | `~/.claude/skills/` | 支持 `CLAUDE_CONFIG_DIR` 覆盖为 `$CLAUDE_CONFIG_DIR/skills` | `native-local` |
| Anthropic | `claude-desktop` (`claude-app`) | Claude Desktop（Windows 桌面端） | 原生技能 ZIP + 本地只读 MCP | `dist/claude-desktop/<skill>.zip` | Chat 本地只读 MCP（`xian mcp-serve`）；完整 CLI 请用内置本地 `claude-code` | `mcp-readonly-or-claude-code` |
| Anysphere | `cursor` (`cursor-ide`, `cursor-agent`) | Cursor IDE & Terminal Agent | `.cursor/skills/` | `~/.cursor/skills/` | 兼容读取 `.agents/skills/`、`.claude/skills/`、`.codex/skills/`（默认仅写 `.cursor/skills/` 防重复） | `native-local` |
| AWS | `kiro` (`kiro-ide`, `kiro-cli`) | Kiro IDE & Kiro CLI | `.kiro/skills/` | `~/.kiro/skills/` | Kiro CLI 3.7.1+ 同时兼容 `.agents/skills/` | `native-local` |

---

## 3. 各平台详细接入指南、验证状态与边界说明

### 3.1 阿里系：`qoder` / `qoder-cn` / `lingma` / `qwen-code`

#### `qoder`（Qoder 国际版 IDE & `qodercli`）与 `qoder-cn`（Qoder 国内版 IDE）
- **官方文档**：
  - 国际版：`https://docs.qoder.com/cli/Skills`、`https://docs.qoder.com/extensions/skills`（核实日期：2026-12-03）
  - 国内版：`https://docs.qoder.cn/user-guide/skills`（核实日期：2026-12-03）
- **路径与隔离要点**：
  - 项目级均为 `<project>/.qoder/skills/<skill>/SKILL.md`（同时安装两者时自动物理去重）。
  - 用户级严格分离：国际版为 `%USERPROFILE%\.qoder\skills\`（应用数据 `%APPDATA%\Qoder`），国内版为 `%USERPROFILE%\.qoder-cn\skills\`（应用数据 `%APPDATA%\Qoder CN`）。
- **安装命令**：
  ```powershell
  .\.venv\Scripts\xian.exe install --platform qoder --project . --user
  .\.venv\Scripts\xian.exe install --platform qoder-cn --project . --user
  ```
- **手动触发与 CLI 调用**：在对话中直接自然语言提问或输入 `/xian`；Agent 终端为 PowerShell 时调用 `& "$env:USERPROFILE\.xian-skills\bin\xian.ps1"`，CMD 时调用 `"%USERPROFILE%\.xian-skills\bin\xian.cmd"`。

#### `lingma`（阿里云通义灵码插件及存量客户端）
- **官方文档**：`https://help.aliyun.com/zh/lingma/guide-for-using-skills`（核实日期：2026-12-03）
- **产品演进边界**：通义灵码全新独立 IDE 已整合演进至 Qoder 国内版（`qoder-cn`），但 VS Code / JetBrains 中的**通义灵码插件**及存量灵码客户端仍独立读取 `.lingma/skills/` 与 `%USERPROFILE%\.lingma\skills\`。若同时使用灵码插件与 Qoder 国内版，可执行 `--platform lingma,qoder-cn`。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform lingma --project . --user`

#### `qwen-code`（Qwen Code CLI）
- **官方文档**：`https://qwenlm.github.io/qwen-code-docs/zh/users/features/skills/`（核实日期：2026-12-03）
- **路径与优先级**：项目级 `.qwen/skills/` > 共享 `.agents/skills/` > 用户级 `~/.qwen/skills/` > 共享 `~/.agents/skills/`。支持在终端会话中用 `/skills` 查看已加载技能及 `/skills reload` 热重载。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform qwen-code --project . --user`

---

### 3.2 字节跳动系：`trae` / `trae-cn` / `doubao-work`（及生态边界说明）

> **字节生态概念澄清**：
> - **TRAE / TRAE CN / SOLO / `trae-cli`**：开发者本地 IDE 与 CLI Agent，具备直接读写本机目录与执行终端命令能力（`trae` 与 `trae-cn`）。其中 SOLO 模式与 `trae-cli` 共用 `.trae/skills/` 体系（`trae-cli` 已注册为 `trae` 别名）。
> - **豆包桌面端「工作模式 -> 本地电脑」**（`doubao-work`）：面向办公与通用任务的桌面 Agent，需通过 UI 上传技能 ZIP 包，且**必须切换到「本地电脑」执行环境**才能调用本机 `xian` 与 MuMu ADB；「云端工作空间 / 云电脑」或网页版豆包无法访问本机模拟器。
> - **火山引擎 Ark Coding Plan / Coze（扣子）云端智能体**：前者是模型 API 订阅计划（配置在 TRAE、Claude Code、Cursor 等宿主客户端中使用，不单独设平台目录），后者运行在云端容器，均不直接访问玩家本机 Windows 模拟器。

#### `trae`（国际版）与 `trae-cn`（国内版）
- **官方文档**：
  - 国际版：`https://docs.trae.ai/ide/skills?_lang=en`（核实日期：2026-12-03）
  - 国内版：`https://docs.trae.cn/ide_skills`（核实日期：2026-12-03）
- **路径与隔离要点**：
  - 项目级共享 `<project>/.trae/skills/<skill>/SKILL.md`（兼容 `.agents/skills/`）。
  - 用户级严格分离：国际版 `%USERPROFILE%\.trae\skills\`，国内版 `%USERPROFILE%\.trae-cn\skills\`（注意国内版配置中心位于 `~/.trae-cn/`）。
  - `SKILL.md` 已移除非标字段并将 `description` 控制在 200 字符以内，兼容 TRAE UI 导入校验。
- **安装命令**：
  ```powershell
  .\.venv\Scripts\xian.exe install --platform trae --project . --user
  .\.venv\Scripts\xian.exe install --platform trae-cn --project . --user
  ```

#### `doubao-work`（豆包工作）
- **官方文档**：`https://www.doubao.com/work/docs/zh-cn/articles/081010973544-skills`（核实日期：2026-12-03）
- **生成产物**：运行 `.\.venv\Scripts\xian.exe install --platform doubao-work` 后在 `%USERPROFILE%\.xian-skills\dist\` 生成两类上传包：
  1. **单技能独立包（推荐逐个上传）**：`dist/doubao-work/<skill>.zip`（共 9 个，每个包顶层为 `<skill>/SKILL.md`，兼容性最佳）。
  2. **向后兼容集合包**：`dist/xian-skills-doubao-work.zip`（顶层包含全部 9 个技能文件夹）。
- **手动导入与执行前提**：打开豆包桌面客户端 → 进入**工作（Work）** → **技能 → 上传技能**导入所需 ZIP → 新建任务时**必须选择「本地电脑」模式**。

---

### 3.3 腾讯系：`codebuddy` 与 `workbuddy`（严格分离）

#### `codebuddy`（腾讯云代码助手 CodeBuddy IDE / 插件 / CLI）
- **官方文档**：`https://www.codebuddy.cn/docs/ide/Features/Skills`、`https://www.codebuddy.ai/docs/cli/skills`（核实日期：2026-12-03）
- **路径规范**：项目级 `<project>/.codebuddy/skills/<skill>/SKILL.md`，用户级 `%USERPROFILE%\.codebuddy\skills\<skill>\SKILL.md`。
- **隔离说明**：`codebuddy` 面向研发 IDE 与 `codebuddy` CLI；与办公桌面 Agent `workbuddy` 目录完全独立，安装器绝不混写。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform codebuddy --project . --user`

#### `workbuddy`（腾讯 WorkBuddy 桌面 Agent）
- **官方文档**：`https://www.tencentcloud.com/zh/document/product/1316/84503`（核实日期：2026-12-03）
- **路径与 ZIP 规范**：
  - 用户级：`%USERPROFILE%\.workbuddy\skills\<skill>\SKILL.md`；项目级：`<project>/.workbuddy/skills\<skill>\SKILL.md`。
  - 上传包：`%USERPROFILE%\.xian-skills\dist\xian-skills-workbuddy.zip`（ZIP 顶层直接是 `xian/SKILL.md` 等 9 个技能文件夹，无外层 `skills/` 包装）。
- **历史真机验证记录**：在 `v0.1.2-alpha` 阶段已于第二台真实 Windows 电脑完成本地目录安装、ZIP 导入与固定启动器 `%USERPROFILE%\.xian-skills\bin\xian.cmd` 实测调用；本次重构升级后的代码仅完成自动化单元与跨 Shell 合成测试，未冒充在新客户端会话重新人工点测。

---

### 3.4 智谱与月之暗面：`zcode` / `kimi-code`

#### `zcode`（智谱 ZCode 桌面 ADE）
- **官方文档**：`https://zcode.z.ai/cn/docs/skill`（核实日期：2026-12-03）
- **智谱生态概念澄清**：**GLM Coding Plan** 是智谱面向编码工具提供的模型订阅套餐（可接入 ZCode、Claude Code、Cursor、Cline 等客户端），本身没有独立技能目录；智谱官方本地 Agentic 开发环境为 **ZCode**（平台 ID：`zcode`）。而 AutoGLM 浏览器/手机云端助手不直接操作宿主机 Windows Python 与本地仓库。
- **路径规范**：首选项目级 `.zcode/skills/` 与用户级 `%USERPROFILE%\.zcode\skills\`；ZCode 同时兼容扫描 `.agents/skills/`、`.claude/skills/`、`.codex/skills/`（安装器默认仅写 `.zcode/skills/` 以防重复加载）。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform zcode --project . --user`

#### `kimi-code`（Kimi Code CLI）
- **官方文档**：`https://www.kimi.com/code/docs/kimi-code-cli/customization/skills.html`（核实日期：2026-12-03）
- **适用范围**：仅限本地终端运行的 **Kimi Code CLI**（支持 `/skill:<name>` 显式调用），不包含 Kimi 网页版聊天。
- **路径与环境变量**：首选 `.kimi-code/skills/` 与 `~/.kimi-code/skills/`；若设置了环境变量 `KIMI_CODE_HOME`，用户级目录自动解析为 `$KIMI_CODE_HOME/skills`。Kimi Code 同时兼容读取 `.agents/skills/`，因此安装器不再同时向 `.agents/skills/` 双写，避免出现同名技能变体冲突。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform kimi-code --project . --user`

---

### 3.5 Google 系：`gemini-cli` / `antigravity`

#### `gemini-cli`（Google Gemini CLI）
- **官方文档**：`https://geminicli.com/docs/cli/skills/`（核实日期：2026-12-03）
- **路径与特殊优先级提醒**：
  - 首选专用目录：项目级 `.gemini/skills/`，用户级 `~/.gemini/skills/`（支持 `GEMINI_CLI_HOME` 覆盖）。
  - **重要优先级差异**：根据 Gemini CLI 官方文档，在同一作用域内 **`.agents/skills/` 优先级高于 `.gemini/skills/`**！如果当前仓库曾为其他平台生成过旧版 `.agents/skills/xian*`，安装器会输出 `duplicate_warnings` 提醒，避免旧副本遮蔽 `.gemini/skills/`。
  - 在 Gemini CLI 会话中可通过 `/skills list`、`/skills reload` 管理技能；模型调用 `activate_skill` 时会弹出安全确认提示。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform gemini-cli --project . --user`

#### `antigravity`（Google Antigravity App / IDE / `agy` CLI）
- **官方文档**：`https://antigravity.google/docs/skills`（核实日期：2026-12-03）
- **路径规范（三端统一最新规范）**：
  - 项目级：`<project>/.agents/skills/<skill>/SKILL.md`
  - 用户级全局共享目录：`%USERPROFILE%\.gemini\config\skills\<skill>\SKILL.md`（Antigravity App、IDE 与 CLI 共享）。
  - 旧版实验目录（如 `.agent/skills/`、`~/.gemini/antigravity/skills/`）已归入 `legacy_dirs`，仅用于检测与重复提醒，不再新写入过时路径。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform antigravity --project . --user`

---

### 3.6 Anthropic 系：`claude-code` 与 `claude-desktop`（四模式清晰分层）

#### `claude-code`（Claude Code CLI / IDE 插件 / Claude Desktop 内置本地 Code 页）
- **官方文档**：`https://code.claude.com/docs/en/skills`（核实日期：2026-12-03）
- **路径规范**：项目级 `.claude/skills/`，用户级 `~/.claude/skills/`；若设置了 `CLAUDE_CONFIG_DIR`，用户级自动映射为 `%CLAUDE_CONFIG_DIR%\skills\`。支持 `/xian` 等斜杠调用及自动按需加载。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform claude-code --project . --user`

#### `claude-desktop`（Claude Desktop Windows 桌面端）
- **官方文档**：
  - 自定义技能上传：`https://support.claude.com/en/articles/12512198-how-to-create-custom-skills`
  - 本地 MCP 配置：`https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop`
  - Windows Cowork 沙箱说明：`https://support.claude.com/en/articles/13521390-cowork-on-windows`
- **四种模式能力边界（严禁混淆）**：

| Claude Desktop 模式 | 能否连接宿主机 MuMu ADB / 抓包 | 推荐接入方式 | 说明 |
| --- | --- | --- | --- |
| **1. Chat + 本地只读 MCP（推荐查表/版本/换算）** | **不连 ADB / 不抓包**（仅安全读取本地已有仓库数据） | `xian mcp-config --write` | 通过宿主机 stdio 启动 `xian mcp-serve`，支持查询已有快照、中文目录索引、配置表筛选/关联与 PVP 客户端系数换算 |
| **2. Chat 原生 Upload a skill** | **不能**（运行于 Anthropic 云端代码容器） | 上传 `dist/claude-desktop/<skill>.zip` | 需开启 Code execution；仅用于为对话提供《一念逍遥》分析流程、四级结论纪律与离线上传的小文件解读；必须逐个上传单技能 ZIP（不能传 9 合 1 大包） |
| **3. Desktop 内置本地 Claude Code 页** | **完全支持**（宿主机本地执行 + 权限确认） | 安装 `claude-code` 平台 | 需要执行 `client sync --yes`、Lua 反编译、资源导出或本机抓包时，请切换到本地 Claude Code 模式 |
| **4. Cowork 模式** | **不支持直连宿主机 ADB/Venv** | 不作为 MuMu 联机通道 | Windows Cowork 运行在隔离的 Linux 虚拟机（VM）沙箱中，仅能读写授权挂载文件夹，无法直接操作宿主机 Windows `.venv` 或 MuMu ADB |

- **接入 Claude Desktop 本地只读 MCP 步骤**：
  ```powershell
  # 1) 先预览即将合并到 claude_desktop_config.json 的 JSON 片段（默认只读，不改文件）
  .\.venv\Scripts\xian.exe mcp-config

  # 2) 确认无误后自动备份原配置并幂等合并 mcpServers["xian-skills"]（保留已有的其他 MCP Server）
  .\.venv\Scripts\xian.exe mcp-config --write

  # 3) 生成单技能原生上传包（可选，位于 %USERPROFILE%\.xian-skills\dist\claude-desktop\<skill>.zip）
  .\.venv\Scripts\xian.exe install --platform claude-desktop
  ```
  > **MSIX 商店版路径提示**：若你的 Claude Desktop 通过 MSIX 安装，Windows 可能将配置虚拟化重定向到 `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json`。`xian mcp-config` 会自动探测并提示该路径；你也可以通过 `--target-config <路径>` 指定目标文件，重启 Claude Desktop 后生效。

---

### 3.7 OpenAI / Cursor / AWS：`codex` / `cursor` / `kiro`

#### `codex`（OpenAI Codex CLI / Desktop / IDE 扩展）
- **官方文档**：`https://developers.openai.com/codex/skills`（核实日期：2026-12-03）
- **路径规范**：官方现行标准首选项目级 `.agents/skills/` 与用户级 `~/.agents/skills/`（旧版 `~/.codex/skills/` 归入 `legacy_dirs`，支持 `CODEX_HOME` 检测）。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform codex --project . --user`

#### `cursor`（Cursor IDE & Terminal Agent）
- **官方文档**：`https://cursor.com/docs/skills`（核实日期：2026-12-03）
- **路径规范**：首选项目级 `.cursor/skills/` 与用户级 `~/.cursor/skills/`。Cursor 同时兼容扫描 `.agents/skills/`、`.claude/skills/`、`.codex/skills/`，因此安装器仅写入 `.cursor/skills/` 以避免在列表中出现重复技能。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform cursor --project . --user`

#### `kiro`（AWS Kiro IDE & Kiro CLI）
- **官方文档**：`https://kiro.dev/docs/skills/`（核实日期：2026-12-03）
- **路径规范**：项目级 `.kiro/skills/`，用户级 `~/.kiro/skills/`（Kiro CLI 3.7.1+ 同时兼容 `.agents/skills/`）。
- **安装命令**：`.\.venv\Scripts\xian.exe install --platform kiro --project . --user`

---

## 4. 平台级验证矩阵（截至本次交付）

以下 9 项指标严格区分**本机自动化测试已验证（✅）**与**待真机客户端 UI 手工点测（⏳）**：

| 检查项 | 16 个目录型平台 | `workbuddy` ZIP | `doubao-work` ZIP | `claude-desktop` (ZIP + MCP) |
| --- | --- | --- | --- | --- |
| 1. 官方路径/包结构核实（2026-12-03） | ✅ 已核实官方文档 | ✅ 已核实 | ✅ 已核实 | ✅ 已核实 |
| 2. 项目级安装测试 | ✅ 自动化通过 | ✅ 自动化通过 | N/A（仅 ZIP） | N/A（ZIP + MCP） |
| 3. 用户级安装测试 | ✅ 自动化通过 | ✅ 自动化通过 | N/A（仅 ZIP） | N/A（ZIP + MCP） |
| 4. 共享路径去重与 `--force` 备份测试 | ✅ 自动化通过 | ✅ 自动化通过 | ✅ 自动化通过 | ✅ 自动化通过 |
| 5. ZIP 上传包布局与安全过滤校验 | N/A | ✅ 顶层多技能目录 | ✅ 集合包 + 9 单包 | ✅ 9 独立单技能包 |
| 6. `SKILL.md` 标准校验（无 `whenToUse` / 无断链） | ✅ 9 技能全通过 | ✅ 9 技能全通过 | ✅ 9 技能全通过 | ✅ 9 技能全通过 |
| 7. Windows 跨 Shell / 中文空格括号路径测试 | ✅ CMD / PS / Git Bash | ✅ CMD / PS / Git Bash | ✅ CMD / PS / Git Bash | ✅ MCP stdio + 启动器 |
| 8. 本地只读 MCP 协议握手与安全护栏测试 | 可选复用 `mcp-serve` | 可选复用 `mcp-serve` | N/A | ✅ 自动化通过 |
| 9. 真实客户端 UI 对话自动触发（`invocation_verified`） | ⏳ 待客户端内实测 | ⏳ `v0.1.2-alpha` 历史实测通过，新版待复测 | ⏳ 待导入客户端实测 | ⏳ 待重启客户端实测 |

---

## 5. 多平台常见排障

| 现象 | 原因 | 解决方法 |
| --- | --- | --- |
| 装了国内版 Qoder 或 TRAE，但用户级技能没出现 | 误装到了国际版 `qoder` / `trae`（`~/.qoder` / `~/.trae`）而非国内版 `~/.qoder-cn` / `~/.trae-cn` | 重新执行 `xian install --platform qoder-cn --user` 或 `--platform trae-cn --user` |
| 客户端技能列表里出现两份同名 `xian` | 同一工作区既有专用目录（如 `.cursor/skills` 或 `.gemini/skills`），又残留了早期生成的 `.agents/skills` | 查看 `xian install` 输出的“多目录同名副本提醒”，保留一份目录并移除旧副本 |
| Windows 中文用户名下执行 `xian.cmd` 报路径找不到 | 旧版 `install.ps1` 用 ASCII 编码损坏了中文路径文件 | 重新运行新版 `installers\windows\install.ps1` 或 `.\.venv\Scripts\xian.exe init` 重建 UTF-8 启动器 |
| Claude Desktop 上传 ZIP 报格式错误或多个 `SKILL.md` | 上传了多技能集合包，而非单技能包 | 上传 `%USERPROFILE%\.xian-skills\dist\claude-desktop\<skill>.zip` 中的单个技能包 |
| Claude Desktop 修改配置后仍看不到 `xian-skills` MCP | 1) 未完全退出重启 Claude；2) MSIX 商店版读取了 `LocalCache` 重定向目录 | 运行 `.\.venv\Scripts\xian.exe mcp-config` 查看检测到的 MSIX 路径，用 `--target-config <路径> --write` 写入并在任务栏托盘彻底退出重启 Claude |
| 源码之外单独 `pip install .` 后运行 `xian install` 提示找不到 `skills/` | `skills/` 位于源码仓库根目录，未随 wheel 内嵌 | 保持克隆的源码仓库目录执行安装，或通过 `--source <仓库路径>\skills` 指定技能源 |
