# 选择 AI 客户端

在[安装命令](first-run.md)里把 `cursor` 换成下表的 ID。也可以用 `xian platforms --detect` 查看本机检测结果。以 `xian platforms --platform <ID>` 和安装预览为准。已支持目录分发或打包，不代表每个版本都已实测触发。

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

## 选择安装范围

默认按检测结果安装到项目目录；检测不到客户端时回退到 `.agents/skills/`。显式指定 `-Platform` 可避免误选。共享目录只写入一次。检查和更新已有技能见[更新与检查](first-run.md#更新与检查)。

## 需要手动操作的客户端

- WorkBuddy：可用目录安装，也可导入 `dist/xian-skills-workbuddy.zip`。
- 豆包工作：从 `dist/doubao-work/` 选单技能 ZIP，或导入 `dist/xian-skills-doubao-work.zip`。使用本地电脑模式。
- Claude Desktop：Chat 上传用 `dist/claude-desktop/` 下的单技能包。云端执行环境不能直接访问本机账本；需要本地命令的任务改用支持本机终端的客户端。连接只读 MCP 前用 `xian mcp-config` 预览，确认后 `xian mcp-config --write` 备份合并，重启桌面端。

`dist/` 在工具主目录（默认 `%USERPROFILE%\.xian-skills`）下。升级后重新导入 ZIP 并新开会话。平台发现和冲突问题见[排障](troubleshooting.md)。


<details>
<summary>平台文档出处（历史核对）</summary>

- **官方文档**：`https://help.aliyun.com/zh/lingma/guide-for-using-skills`（核实日期：2026-12-03）
- **官方文档**：`https://qwenlm.github.io/qwen-code-docs/zh/users/features/skills/`（核实日期：2026-12-03）
- **官方文档**：`https://www.doubao.com/work/docs/zh-cn/articles/081010973544-skills`（核实日期：2026-12-03）
- **官方文档**：`https://www.codebuddy.cn/docs/ide/Features/Skills`、`https://www.codebuddy.ai/docs/cli/skills`（核实日期：2026-12-03）
- **官方文档**：`https://www.tencentcloud.com/zh/document/product/1316/84503`（核实日期：2026-12-03）
- **官方文档**：`https://zcode.z.ai/cn/docs/skill`（核实日期：2026-12-03）
- **官方文档**：`https://www.kimi.com/code/docs/kimi-code-cli/customization/skills.html`（核实日期：2026-12-03）
- **官方文档**：`https://geminicli.com/docs/cli/skills/`（核实日期：2026-12-03）
- **官方文档**：`https://antigravity.google/docs/skills`（核实日期：2026-12-03）
- **官方文档**：`https://code.claude.com/docs/en/skills`（核实日期：2026-12-03）
- **官方文档**：`https://developers.openai.com/codex/skills`（核实日期：2026-12-03）
- **官方文档**：`https://cursor.com/docs/skills`（核实日期：2026-12-03）
- **官方文档**：`https://kiro.dev/docs/skills/`（核实日期：2026-12-03）

</details>
