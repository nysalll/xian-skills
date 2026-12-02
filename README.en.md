# xian-skills

Local research toolkit and cross-platform AI agent skills for the game 一念逍遥 (`v0.1.2-alpha`, Python package version `0.1.2`).

The toolkit runs on the player's own Windows PC across major Android emulators (MuMu 12/X/6, LDPlayer 3/4/9/14, Nox 32/64-bit, BlueStacks 4/5/Hyper-V Intl & CN, MEmu, Tencent GameLoop, Tencent MyApp PC, Android Studio AVD) and standard ADB devices. MuMu Player 12 keeps a historical real-device record (`real_device_verified: true`); that record does not re-verify this multi-emulator refactor on hardware. Additional emulator adapters are covered by isolated synthetic unit tests (`real_device_verified: false`; see [docs/emulators.md](docs/emulators.md)). It inspects local emulator state, reads game clients (`com.leiting.xian` official and `com.leiting.m71` zhengdao) installed by the player, manages content-addressed immutable snapshots, decodes and indexes Lua config tables, compares versions or channels, analyzes activity rewards/costs, exports client assets, and parses user-authorized local packet captures.

This repository does not contain game client files, account credentials, packet captures, or unredistributable third-party binaries, and `xian` itself never uploads player data to external servers.

## Supported AI Agent Platforms (18 Platforms)

`xian-skills` provides a single authoritative platform registry (`src/xian_skills/install/registry.py`) and cross-shell Windows launchers (`%USERPROFILE%\.xian-skills\bin\xian.ps1`, `xian.cmd`, and POSIX `xian`, safe across Chinese usernames, spaces, PowerShell, CMD, and Git Bash):

| Vendor / Ecosystem | Platform IDs | Integration Target |
| --- | --- | --- |
| Alibaba / Qoder / Qwen | `qoder`, `qoder-cn`, `lingma`, `qwen-code` | `.qoder/skills/` (`~/.qoder` vs `~/.qoder-cn`), `.lingma/skills/`, `.qwen/skills/` |
| ByteDance | `trae`, `trae-cn`, `doubao-work` | `.trae/skills/` (`~/.trae` vs `~/.trae-cn`); `dist/doubao-work/<skill>.zip` + bundle ZIP (requires "Local Computer" mode) |
| Tencent | `codebuddy`, `workbuddy` | `.codebuddy/skills/` and `.workbuddy/skills/` strictly separated + `dist/xian-skills-workbuddy.zip` |
| Zhipu / Moonshot | `zcode`, `kimi-code` | `.zcode/skills/`, `.kimi-code/skills/` (honors `KIMI_CODE_HOME`) |
| Google | `gemini-cli`, `antigravity` | `.gemini/skills/` (honors `GEMINI_CLI_HOME`); `.agents/skills/` + `~/.gemini/config/skills/` |
| OpenAI / Cursor / AWS | `codex`, `cursor`, `kiro` | `.agents/skills/` (Codex), `.cursor/skills/` (Cursor), `.kiro/skills/` (Kiro) |
| Anthropic | `claude-code`, `claude-desktop` | `.claude/skills/` (honors `CLAUDE_CONFIG_DIR`); `dist/claude-desktop/<skill>.zip` + safe read-only local MCP (`xian mcp-serve`) |

## Install & Verify

```powershell
# Preview planned targets without modifying any files
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -DryRun

# Create .venv, write cross-shell launchers, and install project skills (non-intrusive auto detection)
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# Optional: target specific platforms or user-level directories (-Force backs up existing modified skills)
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User -Platform qoder,trae,claude-code,cursor

# Inspect detected agent clients, emulators, local environment, and feature readiness
.\.venv\Scripts\xian.exe platforms --detect
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe init
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
```

### Claude Desktop Read-Only Local MCP

For Claude Desktop Chat on Windows, `xian` includes a zero-dependency stdlib stdio MCP server (`xian mcp-serve`) exposing only read-only tools (`xian_version`, `xian_status_summary`, `xian_snapshots_list`, `xian_catalog_query`, `xian_table_query`, `xian_research_pvp_calc`) while blocking `--yes` mutations, shell execution, path traversal, and `captures/` access:

```powershell
.\.venv\Scripts\xian.exe mcp-config          # Preview JSON config & detect MSIX path redirection
.\.venv\Scripts\xian.exe mcp-config --write  # Backup existing config and merge mcpServers["xian-skills"]
```

For full local CLI execution (ADB sync, Lua decompilation, packet capture) inside Claude Desktop, switch to its local **Claude Code** tab (`claude-code` platform).

## Layout & Boundaries

- `skills/` — 9 standard Agent Skills (`xian`, `xian-setup`, `xian-client`, `xian-lua`, `xian-capture`, `xian-assets`, `xian-research`, `xian-events`, `xian-updates`)
- `src/xian_skills/` — unified `xian` CLI, platform registry, launchers, read-only MCP server, and analysis modules
- `docs/platforms.md` — detailed 18-platform directory priority, ZIP layouts, MCP boundaries, and troubleshooting
- `docs/emulators.md` — multi-emulator support matrix, ADB anti-conflict policy, multi-instance selection, and capability layers

Commands that copy client files, download the pinned LuaJIT decompiler, record traffic, inspect processes, or clean cache require `--yes` and exit with code `4` until the user explicitly confirms. Client config values do not equal server-side combat resolution; reports separate confirmed facts, supported inferences, hypotheses, and unknowns.

See [README.md](README.md) for the complete Chinese documentation.
