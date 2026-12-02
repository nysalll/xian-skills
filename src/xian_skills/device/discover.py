"""Discover local adb executables and multi-emulator ADB endpoints."""

from __future__ import annotations

import os
from pathlib import Path

from xian_skills.config.model import home_dir, normalize_path_str
from xian_skills.device.adb import Adb, adb_source_kind_from_path, adb_version, which_adb
from xian_skills.device.emulators.registry import (
    collect_discovered_adb_binaries,
    discover_autoconnect_endpoints,
)
from xian_skills.device.emulators.winreg_probe import ProbeContext


def _add_adb(found: list[str], path: Path | str | None) -> None:
    if not path:
        return
    cleaned = normalize_path_str(path)
    if not cleaned:
        return
    item = Path(cleaned)
    if item.is_file():
        try:
            norm = os.path.normcase(str(item.resolve()))
        except OSError:
            norm = os.path.normcase(str(item))
        for existing in found:
            try:
                ex_norm = os.path.normcase(str(Path(existing).resolve()))
            except OSError:
                ex_norm = os.path.normcase(str(existing))
            if ex_norm == norm:
                return
        found.append(str(item))


def _candidate_adbs(explicit: str = "", ctx: ProbeContext | None = None) -> list[str]:
    found: list[str] = []
    if explicit:
        _add_adb(found, explicit)
        _add_adb(found, which_adb(explicit))

    probe = ctx or ProbeContext()
    for row in collect_discovered_adb_binaries(probe):
        _add_adb(found, row["path"])

    # System PATH & standard Android SDK Platform-Tools locations
    if probe.drive_roots is None:
        _add_adb(found, which_adb())
        local = probe.env.get("LOCALAPPDATA", "")
        direct = [
            home_dir() / "tools" / "platform-tools" / "adb.exe",
            Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe" if local else None,
            Path(r"C:\platform-tools\adb.exe"),
            Path(r"C:\Android\platform-tools\adb.exe"),
        ]
        for item in direct:
            _add_adb(found, item)
    else:
        for env_key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
            sdk_val = probe.env.get(env_key, "")
            if sdk_val:
                _add_adb(found, Path(sdk_val) / "platform-tools" / "adb.exe")

    return found


def inspect_adb_candidates(candidates: list[str]) -> dict:
    details = [adb_version(path) for path in candidates[:8]]
    releases = {row.get("release") for row in details if row.get("release")}
    protocols = {row.get("protocol") for row in details if row.get("protocol")}
    conflict = len(releases) > 1 or len(protocols) > 1
    warning = None
    if conflict:
        summary = ", ".join(
            f"{Path(row['path']).parent.name}/{Path(row['path']).name} ({row.get('release') or row.get('protocol')})"
            for row in details
        )
        warning = (
            f"检测到多套不同版本的 adb：{summary}。"
            "多套不同版本 ADB Server 争抢端口会导致模拟器变成 offline；"
            "xian-skills 默认优先复用已运行的 ADB Server，绝不强杀或覆盖模拟器自带 adb.exe。"
            "如需固定指定，可执行 xian init --adb <路径>。"
        )
    return {"details": details, "version_conflict": conflict, "warning": warning}


def discover_endpoints(ctx: ProbeContext | None = None) -> list[dict]:
    """Discover confirmed local loopback emulator endpoints eligible for safe auto-connect."""
    return discover_autoconnect_endpoints(ctx)


def choose_adb(explicit: str = "", ctx: ProbeContext | None = None) -> tuple[str | None, list[str]]:
    candidates = _candidate_adbs(explicit, ctx=ctx)
    if not candidates:
        return None, []
    if explicit:
        cleaned = normalize_path_str(explicit)
        if cleaned and Path(cleaned).is_file():
            return str(Path(cleaned)), candidates

    sources = [adb_source_kind_from_path(c) for c in candidates]
    emulator_brands = {s for s in sources if s not in {"android-sdk", "other"}}
    # When multiple emulator brands coexist and standard Android SDK adb is present, prefer neutral SDK adb
    if len(emulator_brands) > 1 and "android-sdk" in sources:
        idx = sources.index("android-sdk")
        return candidates[idx], candidates
    return candidates[0], candidates


def list_devices(
    exe: str,
    auto_connect: bool = True,
    endpoints: list[dict] | None = None,
) -> dict:
    adb = Adb(exe)
    before = adb.devices()
    connected = []
    if auto_connect:
        online = {row["serial"] for row in before if row.get("state") == "device"}
        offline = {row["serial"] for row in before if row.get("state") == "offline"}
        for serial in sorted(offline):
            rec = adb.reconnect(serial)
            connected.append({"serial": serial, "action": "reconnect_offline", "message": rec.get("connect", "")})
        for item in endpoints or []:
            serial = item["serial"]
            if serial in online or serial in offline:
                continue
            message = adb.connect(serial)
            connected.append({"serial": serial, "action": "connect", "message": message, "source": item.get("source")})
    devices = adb.devices()
    if auto_connect:
        still_offline = [row["serial"] for row in devices if row.get("state") == "offline"]
        if still_offline:
            for serial in still_offline:
                rec = adb.reconnect(serial)
                connected.append({"serial": serial, "action": "retry_offline", "message": rec.get("connect", "")})
            devices = adb.devices()
    return {
        "adb": exe,
        "devices": devices,
        "online": [row["serial"] for row in devices if row.get("state") == "device"],
        "offline": [row["serial"] for row in devices if row.get("state") == "offline"],
        "unauthorized": [row["serial"] for row in devices if row.get("state") == "unauthorized"],
        "connect_attempts": connected,
        "endpoints": endpoints or [],
    }
