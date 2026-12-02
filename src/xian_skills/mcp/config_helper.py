"""Claude Desktop local MCP configuration generator and safe idempotent merger."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from xian_skills.config.model import home_dir, normalize_path, user_profile_dir
from xian_skills.errors import XianError
from xian_skills.install.launcher import detect_cli_targets


def default_claude_desktop_config_path(
    *,
    env: dict[str, str] | None = None,
    user_home: Path | None = None,
) -> dict:
    """Resolve Claude Desktop's config path and detect MSIX virtualized Roaming path on Windows."""
    env_map = os.environ if env is None else env
    home = Path(user_home) if user_home is not None else user_profile_dir()

    if os.name == "nt":
        appdata_raw = env_map.get("APPDATA") or ""
        appdata = Path(appdata_raw) if appdata_raw else (home / "AppData" / "Roaming")
        standard_path = appdata / "Claude" / "claude_desktop_config.json"

        localappdata_raw = env_map.get("LOCALAPPDATA") or ""
        localappdata = Path(localappdata_raw) if localappdata_raw else (home / "AppData" / "Local")
        msix_candidates: list[Path] = []
        pkgs = localappdata / "Packages"
        try:
            if pkgs.is_dir():
                for pkg in sorted(pkgs.iterdir()):
                    if pkg.name.startswith("Claude_"):
                        redir = pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
                        if redir.parent.exists() or redir.exists():
                            msix_candidates.append(redir)
        except OSError:
            pass

        warnings = [
            "Claude Desktop 下的本地 MCP 服务仅提供安全只读能力（版本、脱敏状态、已有快照与配置表查询、客户端 PVP 系数换算），不支持同步、抓包等需 --yes 授权的操作。",
            "Cowork 模式运行在隔离 Linux VM 沙箱内，无法直接调用宿主机 MuMu ADB，且部分版本的 Cowork 标签页可能重写配置文件；若需要完整本机 CLI 能力，请使用 Claude Code CLI 或桌面内置本地 Claude Code 标签页。",
        ]
        if msix_candidates:
            warnings.append(
                f"检测到 Microsoft Store (MSIX) 虚拟化目录：{msix_candidates[0]}。MSIX 版 Claude Desktop 可能优先读取该虚拟化路径而非 %APPDATA%\\Claude\\claude_desktop_config.json，必要时可通过 --target-config 指定该文件。"
            )
        return {
            "config_path": standard_path,
            "msix_redirected_paths": [str(p) for p in msix_candidates],
            "warnings": warnings,
        }

    if os.uname().sysname == "Darwin":
        standard_path = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    else:
        standard_path = home / ".config" / "Claude" / "claude_desktop_config.json"

    return {
        "config_path": standard_path,
        "msix_redirected_paths": [],
        "warnings": [
            "本地 MCP 服务仅提供安全只读能力；完整一念逍遥客户端与 MuMu 模拟器工作流需在 Windows 宿主机运行。"
        ],
    }


def build_mcp_server_entry(app_home: Path | None = None) -> dict:
    """Build a reliable stdio MCP server entry for Claude Desktop."""
    root = normalize_path(app_home) if app_home else home_dir()
    targets = detect_cli_targets()
    cmd_wrapper = root / "bin" / "xian.cmd"
    xian_exe = Path(targets["xian_exe"]) if targets.get("xian_exe") else None

    if xian_exe and xian_exe.is_file():
        command = str(xian_exe)
        args = ["mcp-serve"]
    elif os.name == "nt" and cmd_wrapper.is_file():
        command = str(cmd_wrapper)
        args = ["mcp-serve"]
    else:
        command = targets["python_exe"]
        args = ["-m", "xian_skills", "mcp-serve"]

    entry: dict = {
        "command": command,
        "args": args,
    }
    env_override = os.environ.get("XIAN_HOME")
    data_override = os.environ.get("XIAN_DATA")
    env_block: dict[str, str] = {}
    if env_override:
        env_block["XIAN_HOME"] = str(root)
    if data_override:
        env_block["XIAN_DATA"] = str(normalize_path(data_override) or data_override)
    if env_block:
        entry["env"] = env_block
    return entry


def apply_claude_desktop_config(
    *,
    config_file: str | Path | None = None,
    write: bool = False,
    app_home: Path | None = None,
    backup_root: Path | None = None,
    env: dict[str, str] | None = None,
    user_home: Path | None = None,
) -> dict:
    """Generate or safely merge `mcpServers['xian-skills']` into claude_desktop_config.json."""
    root = normalize_path(app_home) if app_home else home_dir()
    bkp_root = Path(backup_root) if backup_root is not None else (root / "backup")
    resolved_info = default_claude_desktop_config_path(env=env, user_home=user_home)

    if config_file:
        target_path = normalize_path(config_file) or Path(config_file)
    else:
        target_path = resolved_info["config_path"]

    entry = build_mcp_server_entry(app_home=root)
    existing_doc: dict = {}
    existed = target_path.is_file()

    if existed:
        raw_text = target_path.read_text(encoding="utf-8-sig").strip()
        if raw_text:
            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise XianError(f"现有 Claude Desktop 配置文件不是合法 JSON，拒绝覆盖：{target_path} ({exc})") from exc
            if not isinstance(parsed, dict):
                raise XianError(f"现有 Claude Desktop 配置文件顶层不是 JSON 对象：{target_path}")
            existing_doc = parsed

    merged = dict(existing_doc)
    servers = merged.get("mcpServers")
    if servers is None:
        servers_copy: dict = {}
    elif isinstance(servers, dict):
        servers_copy = dict(servers)
    else:
        raise XianError(f"现有配置文件中的 mcpServers 字段不是对象，拒绝修改：{target_path}")

    preserved_servers = [name for name in servers_copy if name != "xian-skills"]
    already_up_to_date = servers_copy.get("xian-skills") == entry
    servers_copy["xian-skills"] = entry
    merged["mcpServers"] = servers_copy

    backup_file_str: str | None = None
    status = "preview-only"

    if write:
        if existed and already_up_to_date:
            status = "unchanged"
        else:
            if existed:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                bkp_root.mkdir(parents=True, exist_ok=True)
                bkp_file = bkp_root / f"claude_desktop_config-{stamp}.json"
                shutil.copy2(target_path, bkp_file)
                backup_file_str = str(bkp_file)
                manifest = bkp_root / "manifest.jsonl"
                with manifest.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "timestamp": stamp,
                                "platforms": ["claude-desktop"],
                                "scope": "mcp",
                                "skill": "claude_desktop_config.json",
                                "original_path": str(target_path),
                                "backup_path": backup_file_str,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
            target_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
            tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
            tmp_path.write_text(serialized, encoding="utf-8")
            os.replace(tmp_path, target_path)
            status = "updated" if existed else "created"

    snippet = {"mcpServers": {"xian-skills": entry}}
    return {
        "status": status,
        "written": bool(write and status in {"created", "updated"}),
        "config_path": str(target_path),
        "backup_path": backup_file_str,
        "preserved_mcp_servers": preserved_servers,
        "entry": entry,
        "snippet_json": json.dumps(snippet, ensure_ascii=False, indent=2),
        "msix_redirected_paths": resolved_info["msix_redirected_paths"],
        "warnings": resolved_info["warnings"],
    }
