"""Pick one adb binary and keep using it without conflicting with running emulator ADB servers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from xian_skills.config.model import normalize_path_str
from xian_skills.device.adb import Adb, adb_source_kind_from_path
from xian_skills.device.discover import _candidate_adbs, discover_endpoints
from xian_skills.device.emulators.models import (
    classify_serial_kind,
    is_local_loopback_serial,
    normalize_adb_serial,
)
from xian_skills.device.emulators.registry import (
    correlate_adb_devices,
    discover_all_instances,
    discover_emulators,
    resolve_emulator_filter,
)
from xian_skills.device.emulators.winreg_probe import ProbeContext

_ADB_PROCESS_FILTER = (
    "Name = 'adb.exe' OR Name = 'HD-Adb.exe' OR Name = 'nox_adb.exe' OR Name = 'adb_server.exe'"
)


def adb_source(path: str) -> str:
    return adb_source_kind_from_path(path)


def running_adb_exes() -> list[str]:
    """Return executable paths of currently running ADB server processes (read-only query)."""
    if os.name != "nt":
        return []
    command = (
        f"Get-CimInstance Win32_Process -Filter \"{_ADB_PROCESS_FILTER}\" | "
        "ForEach-Object { $_.ExecutablePath }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    found: list[str] = []
    for line in (result.stdout or "").splitlines():
        path = line.strip()
        if path and Path(path).is_file() and not any(_same(path, prev) for prev in found):
            found.append(path)
    return found


def running_process_names() -> set[str] | None:
    """Query running Windows process names (read-only) to disambiguate active emulators."""
    if os.name != "nt":
        return None
    command = "Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $_.ProcessName + '.exe' }"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    names = {line.strip().lower() for line in (result.stdout or "").splitlines() if line.strip()}
    return names or None


def _same(left: str, right: str) -> bool:
    try:
        return Path(left).resolve() == Path(right).resolve()
    except OSError:
        return os.path.normcase(str(Path(left))) == os.path.normcase(str(Path(right)))


def _type_matches_source(allowed_types: set[str], source: str) -> bool:
    if source == "mumu" and allowed_types & {"mumu12", "mumux", "mumu6"}:
        return True
    if source == "ldplayer" and allowed_types & {"ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"}:
        return True
    if source == "nox" and allowed_types & {"nox", "nox64"}:
        return True
    if source == "bluestacks" and allowed_types & {"bluestacks5", "bluestacks4", "bluestacks4-hyperv"}:
        return True
    if source == "memu" and "memu" in allowed_types:
        return True
    if source == "gameloop" and "gameloop" in allowed_types:
        return True
    if source == "tencent-myapp" and "tencent-myapp" in allowed_types:
        return True
    if source == "android-sdk" and "avd" in allowed_types:
        return True
    return source in allowed_types


def _choose_when_no_server_running(
    candidates: list[dict[str, str]],
    allowed_types: set[str] | None,
    installs: list[Any],
) -> tuple[str, str]:
    if not candidates:
        return "", ""

    # 1. Explicit emulator_type preference
    if allowed_types:
        matched = [item for item in candidates if _type_matches_source(allowed_types, item["source"])]
        if matched:
            return matched[0]["path"], f"当前没有运行中的 ADB 服务，按指定的模拟器类型优先选用 {matched[0]['source']} 自带 adb。"

    # 2. If exactly one emulator brand is currently running and provides an adb binary, prefer it
    running_brands = {inst.emulator_type for inst in installs if getattr(inst, "running", None) is True}
    if running_brands:
        matched_running = [item for item in candidates if _type_matches_source(running_brands, item["source"])]
        distinct_running_sources = {item["source"] for item in matched_running}
        if len(distinct_running_sources) == 1 and matched_running:
            src = matched_running[0]["source"]
            return matched_running[0]["path"], f"当前没有运行中的 ADB 服务，优先使用正在运行的模拟器（{src}）自带 adb。"

    # 3. Multiple emulator brands installed: prefer neutral Android SDK platform-tools if present
    emulator_sources = [item for item in candidates if item["source"] not in {"android-sdk", "other"}]
    distinct_emu_brands = {item["source"] for item in emulator_sources}
    sdk_items = [item for item in candidates if item["source"] == "android-sdk"]
    if len(distinct_emu_brands) > 1 and sdk_items:
        return (
            sdk_items[0]["path"],
            "本机安装了多款不同品牌的模拟器且当前无运行中的 ADB 服务，优先选用中立的 Android SDK platform-tools adb。",
        )

    # 4. Single emulator brand installed: use its bundled adb
    if len(distinct_emu_brands) == 1 and emulator_sources:
        src = emulator_sources[0]["source"]
        return emulator_sources[0]["path"], f"当前没有运行中的 ADB 服务，使用已发现模拟器（{src}）自带的 adb。"

    # 5. Fallback to first candidate (e.g. Android SDK or system PATH adb)
    return candidates[0]["path"], ""


def _discover_local_emulators(
    ctx: ProbeContext | None,
    emulator_type: str,
    emulator_path: str,
    emulator_instance: str,
) -> tuple[ProbeContext, list[Any], list[Any]]:
    if ctx is not None:
        probe = ctx
    else:
        probe = ProbeContext(
            explicit_emulator_type=emulator_type or "auto",
            explicit_emulator_path=emulator_path or "",
            explicit_emulator_instance=emulator_instance or "",
        )
    installs = discover_emulators(probe)
    instances = discover_all_instances(probe, installs=installs)
    return probe, installs, instances


def select_adb(
    explicit: str = "",
    auto_connect: bool = True,
    replace: bool = False,
    emulator_type: str = "auto",
    emulator_path: str = "",
    emulator_instance: str = "",
    target_device: str = "",
    ctx: ProbeContext | None = None,
) -> dict:
    """Choose one adb binary safely. Never kill or overwrite another program's ADB server."""
    explicit_clean = normalize_path_str(explicit)
    probe, installs, instances = _discover_local_emulators(
        ctx,
        emulator_type=emulator_type,
        emulator_path=emulator_path,
        emulator_instance=emulator_instance,
    )

    raw_candidates = (
        _candidate_adbs(explicit_clean) if ctx is None else _candidate_adbs(explicit_clean, probe)
    )
    candidates = [{"path": path, "source": adb_source(path)} for path in raw_candidates]
    running = running_adb_exes()
    requested = explicit_clean if explicit_clean and Path(explicit_clean).is_file() else ""
    allowed_types = resolve_emulator_filter(probe.explicit_emulator_type)

    note = ""
    keep_running_client = bool(requested and running and not any(_same(requested, item) for item in running))
    if keep_running_client:
        chosen = running[0]
        note = (
            "检测到已有 ADB 服务在运行，继续复用它，避免换用另一套 adb 客户端时把现有 ADB Server 重启并把模拟器打成 offline。"
            "不会执行 adb kill-server，也不会改写模拟器自带的 adb。"
        )
        if replace:
            note += " 已忽略切换到另一套 adb 的请求。"
    elif requested:
        chosen = requested
    elif running:
        chosen = running[0]
        note = "复用已经启动的 ADB 服务，不另开第二套服务。"
    else:
        chosen, note = _choose_when_no_server_running(candidates, allowed_types, installs)

    distinct_sources = {item["source"] for item in candidates if item.get("source")}
    if len(distinct_sources) > 1 and not note:
        note = "检测到本机同时存在多套 adb（如模拟器自带与 Android SDK），已固定使用当前选中的 adb。"

    if not chosen:
        return {
            "adb": None,
            "source": "",
            "candidates": candidates,
            "running": running,
            "devices": [],
            "online": [],
            "raw_online": [],
            "offline": [],
            "unauthorized": [],
            "paired_aliases": {},
            "emulators": [item.to_dict() for item in installs],
            "instances": [item.to_dict() for item in instances],
            "note": "未找到可用的 adb 可执行文件",
            "diagnosis": "请安装 Android SDK Platform-Tools，或通过 xian init --adb <路径> 指定模拟器自带的 adb.exe。",
            "connect_attempts": [],
        }

    if len(running) > 1:
        conflict_note = (
            "检测到多套 ADB 进程同时在运行，本次不调用 adb，避免不同版本客户端重启 5037 上的服务。"
            "请先关掉多余的 adb 后再查询设备。"
        )
        return {
            "adb": chosen,
            "source": adb_source(chosen),
            "candidates": candidates,
            "running": running,
            "devices": [],
            "online": [],
            "online_details": [],
            "raw_online": [],
            "offline": [],
            "unauthorized": [],
            "paired_aliases": {},
            "emulators": [item.to_dict() for item in installs],
            "instances": [item.to_dict() for item in instances],
            "note": f"{note} {conflict_note}".strip() if note else conflict_note,
            "diagnosis": conflict_note,
            "connect_attempts": [],
        }

    endpoints = (discover_endpoints() if ctx is None else discover_endpoints(probe)) if auto_connect else []
    tool = Adb(chosen)
    before = tool.devices()
    known = {normalize_adb_serial(row["serial"]) for row in before}
    attempts: list[dict[str, Any]] = []

    norm_target = normalize_adb_serial(target_device) if target_device else ""
    remote_blocked_warning = ""
    if norm_target and classify_serial_kind(norm_target) == "remote-network" and norm_target not in known:
        remote_blocked_warning = (
            f"目标设备 {norm_target} 为非本机回环网络地址；出于安全限制，不会自动执行远程 adb connect。"
        )

    if auto_connect:
        # If user explicitly specified a local loopback serial (e.g. 127.0.0.1:62025 or 127.0.0.1:5655),
        # connect that exact local loopback port first without scanning any port ranges.
        if norm_target and is_local_loopback_serial(norm_target) and norm_target not in known:
            attempts.append(
                {
                    "serial": norm_target,
                    "message": tool.connect(norm_target),
                    "source": "explicit_target_device",
                }
            )
            known.add(norm_target)

        for item in endpoints:
            serial = normalize_adb_serial(item["serial"])
            if not is_local_loopback_serial(serial) or serial in known:
                continue
            attempts.append(
                {
                    "serial": serial,
                    "message": tool.connect(serial),
                    "source": item.get("source"),
                    "emulator_type": item.get("emulator_type", ""),
                }
            )
            known.add(serial)

    raw_devices = tool.devices()
    correlated = correlate_adb_devices(raw_devices, instances, ctx=probe)
    devices = correlated["devices"]
    online = correlated["online"]
    offline = correlated["offline"]
    unauthorized = correlated["unauthorized"]

    diag_parts: list[str] = []
    if remote_blocked_warning:
        diag_parts.append(remote_blocked_warning)
    if offline:
        diag_parts.append(
            f"设备 {', '.join(offline)} 处于 offline。切勿再切换另一套 adb.exe 或强杀 ADB 服务；"
            "多套不同版本 ADB 争抢同一端口会导致模拟器离线。请关闭多余的外部 adb 调用程序，或在模拟器设置中重开 ADB 调试。"
        )
    if unauthorized:
        diag_parts.append(
            f"设备 {', '.join(unauthorized)} 处于 unauthorized（未授权调试）。"
            "请在模拟器或 Android 设备弹窗中点击「允许 USB 调试」，并确认已开启开发者选项与 ADB 调试。"
        )

    return {
        "adb": chosen,
        "source": adb_source(chosen),
        "candidates": candidates,
        "running": running,
        "devices": devices,
        "online": online,
        "online_details": correlated["online_details"],
        "raw_online": correlated["raw_online"],
        "offline": offline,
        "unauthorized": unauthorized,
        "paired_aliases": correlated["paired_aliases"],
        "emulators": [item.to_dict() for item in installs],
        "instances": [item.to_dict() for item in instances],
        "note": note,
        "diagnosis": " ".join(diag_parts),
        "connect_attempts": attempts,
    }
