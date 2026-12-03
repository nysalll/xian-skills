# xian-skills

Open-ended AI-assisted local game data research toolkit and cross-platform Agent skills for 《一念逍遥》 (`v0.2.0-alpha.1` pre-release, Python package version `0.2.0a1`).

`xian-skills` runs locally on the player's own Windows PC. It connects to major Android emulators (MuMu 12/X/6, LDPlayer 3/4/9/14, Nox 32/64-bit, BlueStacks 4/5/Hyper-V Intl & CN, MEmu, Tencent GameLoop, Tencent MyApp PC, Android Studio AVD) or standard ADB devices, manages immutable content-addressed snapshots for the official (`com.leiting.xian`) and zhengdao (`com.leiting.m71`) channels, merges APK base assets (`assets/`) with hotfix updates (`files/`), decodes and decompiles LuaJIT scripts (`Lua64` + `Lua32` differential), exports clean `config_lua` tables with full-row field and function line indexes, links foreign keys across tables, compares version updates across sharded tables (`*_partN`) and business logic (`logic-diff`), locates and exports client assets without filename collisions, and provides assumption-labeled mathematical/statistical research utilities.

> **Scope & Epistemic Boundaries**
> - Delivers generic local data research tooling and open-ended AI research workflows. It **does not** provide personal progression rankings, monetization recommendations, or unverified game-mechanic claims.
> - Client config tables and decompiled Lua code reflect client-side display and state logic only; **they do not equal authoritative server-side settlement**.
> - Experimental models (`research pvp`, `research mijing`, `research sim-farm`, and pity/lottery math in `events analyze`) explicitly carry `experimental: true` and `credibility` metadata and must not be presented as proven server rules.
> - This repository contains **no** game client assets, account credentials, packet captures, or unredistributable third-party binaries, and `xian` itself never uploads player data externally.

## Core Capabilities

- **Dual-Source Client Sync & Snapshot Management**: `client sync` and `client import-dir` merge APK `assets/` (`apk_base`) and external `files/` (`hotfix`), flagging single-source partial snapshots as `incomplete: true` via `client inspect`.
- **Dual-Bitness Lua Pipeline & Clean Indexing**: `xian lua build` unpacks `Lua64` + `Lua32`-only shards, deduplicates by logical script identity, caches decompilation incrementally, isolates `config_lua` table exports, and builds `master_index.json`, `function_index.json` (with line spans), and `catalog.json`.
- **Config & Code Retrieval**: Supports catalog search (`query --catalog`), field/function index lookup (`query --index`), table filtering (`query --table`), raw bytecode grep (`lua bc-grep`), function slicing (`lua extract-fn`), context search (`search`), and recursive cross-table link tracing (`query --link`).
- **Shard-Aware Version Diffs & Asset Location**: Pairs suffix-drifted exports, merges `*_partN` shards before primary-key diffing (surfacing `shard_conflict` when duplicate keys disagree), diffs non-config Lua (`updates logic-diff`), and locates/exports bundles via `assets_manifest.json` (`assets locate` / `assets export`).
- **AI Agent Workflows**: 9 standard `SKILL.md` skills and 11 generic technical reference manuals (`skills/*/references/`) distributed across **18 AI Agent platforms**.

## Supported AI Agent Platforms (18 Platforms)

Cross-shell Windows launchers (`%USERPROFILE%\.xian-skills\bin\xian.ps1`, `xian.cmd`, and POSIX `xian`) work safely across Chinese usernames, spaces, PowerShell, CMD, and Git Bash:

| Vendor / Ecosystem | Platform IDs | Integration Target |
| --- | --- | --- |
| Alibaba / Qoder / Qwen | `qoder`, `qoder-cn`, `lingma`, `qwen-code` | `.qoder/skills/` (`~/.qoder` vs `~/.qoder-cn`), `.lingma/skills/`, `.qwen/skills/` |
| ByteDance | `trae`, `trae-cn`, `doubao-work` | `.trae/skills/` (`~/.trae` vs `~/.trae-cn`); `dist/doubao-work/<skill>.zip` + bundle ZIP (requires "Local Computer" mode) |
| Tencent | `codebuddy`, `workbuddy` | `.codebuddy/skills/` and `.workbuddy/skills/` strictly separated + `dist/xian-skills-workbuddy.zip` |
| Zhipu / Moonshot | `zcode`, `kimi-code` | `.zcode/skills/`, `.kimi-code/skills/` (honors `KIMI_CODE_HOME`) |
| Google | `gemini-cli`, `antigravity` | `.gemini/skills/` (honors `GEMINI_CLI_HOME`); `.agents/skills/` + `~/.gemini/config/skills/` |
| OpenAI / Cursor / AWS | `codex`, `cursor`, `kiro` | `.agents/skills/` (Codex), `.cursor/skills/` (Cursor), `.kiro/skills/` (Kiro) |
| Anthropic | `claude-code`, `claude-desktop` | `.claude/skills/` (honors `CLAUDE_CONFIG_DIR`); `dist/claude-desktop/<skill>.zip` + safe read-only local MCP (`xian mcp-serve`) |

## Install, Upgrade & Build Research Dataset

```powershell
# 1. Fresh install (or preview first with -DryRun)
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 2. Upgrading from v0.1.x-alpha (preserves existing config, snapshots, and blobs; backs up and updates skills + references/)
git fetch --tags origin
git checkout v0.2.0-alpha.1
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Force

# 3. Check environment, configure external LuaJIT decompiler, sync dual-source client, and build dataset
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe tools decompiler --install --yes
.\.venv\Scripts\xian.exe client sync --channel official --yes
.\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest
.\.venv\Scripts\xian.exe lua build --channel official --snapshot latest
```

> If you previously synced a single-source snapshot in `v0.1.x-alpha` or built older indexes, re-run `client sync --yes` and `lua build` to include `apk_base` scripts and rebuild clean `config_lua` tables and full-row indexes. Existing snapshots and `config.json` (`SCHEMA_VERSION = 1`) remain intact.

### Claude Desktop Read-Only Local MCP

```powershell
.\.venv\Scripts\xian.exe mcp-config          # Preview JSON config & detect MSIX path redirection
.\.venv\Scripts\xian.exe mcp-config --write  # Backup existing config and merge mcpServers["xian-skills"]
```

## Known Alpha Limitations (`v0.2.0-alpha.1`)

1. **Multi-emulator hardware verification pending**: Aside from historical MuMu 12 testing, adapters for LDPlayer, Nox, BlueStacks, MEmu, GameLoop, MyApp PC, and generic ADB are verified via isolated synthetic tests (`real_device_verified: false`).
2. **Third-party AI GUI invocation pending**: Directory installation, deduplication, ZIP packaging, and read-only MCP are tested automatically, but live GUI skill invocation has not yet been manually verified across all 18 client apps (`invocation_verified: false`).
3. **Open-ended Agent research awaits real user feedback**: Autonomous multi-step reasoning quality across diverse LLM hosts is now entering public Alpha evaluation and is not claimed to be equivalent to any private workspace.
4. **Experimental research models**: `research pvp`, `research mijing` (crit-resist / monster attack inversion), `research sim-farm`, and lottery pity formulas are experimental estimates (`experimental: true`), not proven server rules.
5. **Real-world update, capture, and media edge cases**: Major-version file deletions, full two-version `logic-diff` runs, live capture rotation on devices lacking `tcpdump -C`, and `vgmstream-cli`/`ffmpeg` media pipelines require broader field testing.
6. **Size-based tie-breaker on duplicate Lua bundle entries**: Keeping the larger bytecode payload when identical logical script names differ across bundles addresses observed stub-vs-body packaging, without guaranteeing correctness for every future bundle conflict (`lua64_content_conflicts` warnings are preserved).
7. **Game updates may invalidate parsers or schemas**: Future game patches may alter bundle encryption, table schemas, shard conventions, ZM packet field indices, or built-in fallback coefficients.

## Alpha Testing & Feedback

See [docs/alpha-test.md](docs/alpha-test.md) for the player testing guide and GitHub Issue templates for reporting bugs or suggestions. **Never upload** personal account credentials, unredacted player RIDs, full game client archives, or raw packet captures (`.pcap` / `cap.jsonl`).

See [README.md](README.md) for the complete Chinese documentation.
