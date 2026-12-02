"""LDPlayer (雷电模拟器 3 / 4 / 9 / 14) discovery and multi-instance parser."""

from __future__ import annotations

import os
import re
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import (
    EmulatorInstall,
    EmulatorInstance,
    EmulatorSpec,
    is_loopback_bind_host,
)
from xian_skills.device.emulators.parsers import parse_ldplayer_config, parse_vbox_adb_ports
from xian_skills.device.emulators.winreg_probe import (
    ProbeContext,
    dedupe_paths,
    parse_executable_from_command,
    query_uninstall_entries,
)

def _make_ld_spec(emu_id: str, ver_label: str, aliases: tuple[str, ...]) -> EmulatorSpec:
    return EmulatorSpec(
        id=emu_id,
        brand="LDPlayer",
        series=f"LDPlayer {ver_label}",
        title=f"雷电模拟器 {ver_label} (LDPlayer {ver_label})",
        aliases=aliases,
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\leidian\\ldplayer* [InstallDir / DataDir]",
            "Windows 注册表 Uninstall (LDPlayer* / leidian*)",
            "常见安装目录 LDPlayer\\LDPlayer* 或 ChangZhi\\dnplayer2",
        ),
        main_executables=("dnplayer.exe", "LDPlayer.exe"),
        manager_executables=("dnmultiplayer.exe", "ldmutiplayer.exe", "ldconsole.exe", "dnconsole.exe"),
        adb_executables=("adb.exe",),
        instance_discovery="扫描 vms/leidian<N> 实例目录及 vms/config/leidian<N>.config",
        config_parser="JSON 解析 leidian<N>.config (playerName / adbDebug) + .vbox 转发检查",
        port_discovery="若有绑定在本机的 .vbox 显式转发则为 confirmed；否则仅把 127.0.0.1:(5555+2*N) 标为 candidate，不把 emulator-(5554+2*N) 当成同一实例",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实雷电模拟器环境实机验证。",
        references=(
            "https://www.ldmnq.com/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=(
            "部分雷电版本默认关闭 ADB 调试（basicSettings.adbDebug=0），需在模拟器『设置 -> 其他设置 -> ADB调试』中开启本地连接。",
            "雷电常规多开不在 .vbox 写入静态 5555 转发。127.0.0.1:(5555+2*N) 只是候选端口，不会自动连接，也不会与 emulator-(5554+2*N) 合并，避免把雷电和 Android Studio 模拟器当成同一台设备。",
        ),
    )


LDPLAYER_SPECS: tuple[EmulatorSpec, ...] = (
    _make_ld_spec("ldplayer9", "9", ("ldplayer", "leidian", "leidian9", "ldplayer-9", "ld9")),
    _make_ld_spec("ldplayer14", "14", ("leidian14", "ldplayer-14", "ld14")),
    _make_ld_spec("ldplayer4", "4", ("leidian4", "ldplayer-4", "ld4")),
    _make_ld_spec("ldplayer3", "3", ("leidian3", "ldplayer-3", "ld3", "dnplayer2")),
)

_LD_SPEC_MAP = {s.id: s for s in LDPLAYER_SPECS}
_LEIDIAN_VM_RE = re.compile(r"^leidian(\d+)$", re.I)
_LEIDIAN_CFG_RE = re.compile(r"^leidian(\d+)\.config$", re.I)


def _classify_ld_version(root: Path, hint: str = "") -> str:
    combined = f"{root.name} {root.parent.name} {hint}".lower()
    if "14" in combined:
        return "ldplayer14"
    if "9" in combined:
        return "ldplayer9"
    if "4" in combined:
        return "ldplayer4"
    if "dnplayer2" in combined or "ldplayer3" in combined or "leidian3" in combined:
        return "ldplayer3"
    # Check explicit console hints or default modern series when folder is simply named LDPlayer
    if root.name.lower() == "ldplayer":
        return "ldplayer3"
    return "ldplayer9"


def _normalize_ld_root(candidate: Path, hint: str = "") -> tuple[str, Path] | None:
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if (curr / "dnplayer.exe").is_file() or (curr / "LDPlayer.exe").is_file():
            return _classify_ld_version(curr, hint), curr
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def discover_ldplayer_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str, str, Path | None]] = []  # (path, src, hint, ver, custom_data_dir)

    if ctx.explicit_emulator_path and (
        ctx.explicit_emulator_type in {"auto", "", "ldplayer", "leidian", "ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"}
    ):
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ctx.explicit_emulator_type, "", None))

    reg_keys = (
        (r"SOFTWARE\leidian\ldplayer14", "ldplayer14"),
        (r"SOFTWARE\leidian\ldplayer9", "ldplayer9"),
        (r"SOFTWARE\leidian\ldplayer4", "ldplayer4"),
        (r"SOFTWARE\leidian\ldplayer", "ldplayer3"),
        (r"SOFTWARE\XuanZhi\LDPlayer9", "ldplayer9"),
        (r"SOFTWARE\XuanZhi\LDPlayer4", "ldplayer4"),
        (r"SOFTWARE\XuanZhi\LDPlayer", "ldplayer3"),
        (r"SOFTWARE\ChangZhi\dnplayer2", "ldplayer3"),
    )
    for subkey, hint in reg_keys:
        data_dirs = ctx.registry.query_across_views(subkey, "DataDir")
        custom_vms = Path(normalize_path_str(data_dirs[0][1])) if data_dirs else None
        ver_hits = ctx.registry.query_across_views(subkey, "Version")
        ver = str(ver_hits[0][1]).strip() if ver_hits else ""
        for src, val in ctx.registry.query_across_views(subkey, "InstallDir"):
            if isinstance(val, str) and val.strip():
                candidates.append((Path(normalize_path_str(val)), src, hint, ver, custom_vms))

    uninst = query_uninstall_entries(
        ctx.registry,
        ("LDPlayer14", "LDPlayer9", "LDPlayer4", "LDPlayer", "leidian14", "leidian9", "leidian4", "leidian"),
    )
    for src, info in uninst:
        ver = info.get("DisplayVersion") or ""
        hint = info.get("DisplayName") or src
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, hint, ver, None))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, hint, ver, None))

    known_rels = (
        ("LDPlayer/LDPlayer14", "ldplayer14"),
        ("LDPlayer/LDPlayer9", "ldplayer9"),
        ("LDPlayer/LDPlayer4", "ldplayer4"),
        ("LDPlayer/LDPlayer", "ldplayer3"),
        ("leidian/LDPlayer14", "ldplayer14"),
        ("leidian/LDPlayer9", "ldplayer9"),
        ("leidian/LDPlayer4", "ldplayer4"),
        ("ChangZhi/dnplayer2", "ldplayer3"),
        ("Program Files/LDPlayer14", "ldplayer14"),
        ("Program Files/LDPlayer9", "ldplayer9"),
        ("Program Files/LDPlayer4", "ldplayer4"),
        ("Program Files/LDPlayer", "ldplayer3"),
    )
    for drive in ctx.drives():
        for rel, hint in known_rels:
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", hint, "", None))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() in {"dnplayer.exe", "ldplayer.exe"}:
            candidates.append((proc_exe, f"process:{proc_exe.name}", "", "", None))

    grouped: dict[str, tuple[str, Path, list[str], str, Path | None]] = {}
    for path, src, hint, ver, custom_data in candidates:
        resolved = _normalize_ld_root(path, hint)
        if resolved is None:
            continue
        emu_type, root = resolved
        try:
            norm = os.path.normcase(str(root.resolve()))
        except OSError:
            norm = os.path.normcase(str(root))
        if norm not in grouped:
            grouped[norm] = (emu_type, root, [src], ver, custom_data)
        else:
            et, rt, srcs, ev, ed = grouped[norm]
            if src not in srcs:
                srcs.append(src)
            grouped[norm] = (et, rt, srcs, ev or ver, ed or custom_data)

    installs: list[EmulatorInstall] = []
    for emu_type, root, srcs, ver, custom_data in grouped.values():
        spec = _LD_SPEC_MAP[emu_type]
        main_exe = next((str(root / n) for n in spec.main_executables if (root / n).is_file()), "")
        mgr_exe = next((str(root / n) for n in spec.manager_executables if (root / n).is_file()), "")
        adbs = [str(root / n) for n in spec.adb_executables if (root / n).is_file()]
        vms_root = custom_data if (custom_data and custom_data.is_dir()) else (root / "vms")
        installs.append(
            EmulatorInstall(
                emulator_type=emu_type,
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(root),
                data_dir=str(vms_root) if vms_root.is_dir() else "",
                main_executable=main_exe,
                manager_executable=mgr_exe,
                adb_candidates=adbs,
                installed=True,
                running=ctx.is_dir_running(root),
                discovery_sources=srcs,
                confidence="high",
                limitations=list(spec.limitations),
            )
        )
    return installs


def discover_ldplayer_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    root = Path(install.install_dir)
    vms_dir = Path(install.data_dir) if install.data_dir else (root / "vms")
    if not vms_dir.is_dir():
        return []

    indices: dict[int, dict[str, Path | None]] = {}
    try:
        for entry in sorted(vms_dir.iterdir()):
            if entry.is_dir():
                m = _LEIDIAN_VM_RE.match(entry.name)
                if m:
                    idx = int(m.group(1))
                    indices.setdefault(idx, {"vm_dir": None, "cfg_file": None})["vm_dir"] = entry
    except OSError:
        pass

    cfg_dir = vms_dir / "config"
    if cfg_dir.is_dir():
        try:
            for entry in sorted(cfg_dir.iterdir()):
                if entry.is_file():
                    m = _LEIDIAN_CFG_RE.match(entry.name)
                    if m:
                        idx = int(m.group(1))
                        # Only count orphaned .config if either vm_dir exists or leidian0 default config is present
                        bucket = indices.setdefault(idx, {"vm_dir": None, "cfg_file": None})
                        bucket["cfg_file"] = entry
        except OSError:
            pass

    instances: list[EmulatorInstance] = []
    for idx in sorted(indices):
        vm_dir = indices[idx]["vm_dir"]
        cfg_file = indices[idx]["cfg_file"]
        # Skip stale config-only leftovers when another vm_dir exists and this vm_dir was deleted
        if vm_dir is None and any(v["vm_dir"] is not None for v in indices.values()):
            continue

        inst_name = f"leidian{idx}"
        display_name = inst_name
        adb_debug: bool | None = None
        lims = list(install.limitations)
        evidence = list(install.discovery_sources)
        cfg_used = ""

        if cfg_file is not None and cfg_file.is_file():
            parsed_cfg = parse_ldplayer_config(cfg_file)
            cfg_used = str(cfg_file)
            evidence.append(f"config:{cfg_file}")
            if parsed_cfg["error"]:
                lims.append(parsed_cfg["error"])
            if parsed_cfg["display_name"]:
                display_name = parsed_cfg["display_name"]
            adb_debug = parsed_cfg["adb_debug"]
            if adb_debug is False:
                lims.append("实例配置显示 ADB 调试处于关闭状态 (basicSettings.adbDebug=0)，请先在雷电设置中开启本地 ADB 连接。")

        # Check if .vbox happens to define an explicit port forward
        explicit_port: int | None = None
        ignored_remote_forward = False
        if vm_dir is not None and vm_dir.is_dir():
            evidence.append(f"vm_dir:{vm_dir}")
            try:
                vbox_files = sorted(p for p in vm_dir.iterdir() if p.is_file() and p.suffix.lower() == ".vbox")
            except OSError:
                vbox_files = []
            for vf in vbox_files:
                vinfo = parse_vbox_adb_ports(vf)
                if not vinfo["ports"]:
                    continue
                if not is_loopback_bind_host(vinfo.get("host_ip")):
                    ignored_remote_forward = True
                    evidence.append(f"ignored_nonlocal_vbox:{vf}")
                    continue
                explicit_port = vinfo["ports"][0]
                cfg_used = str(vf)
                evidence.append(f"vbox_forward:{vf}")
                break
        if ignored_remote_forward and explicit_port is None:
            lims.append("实例 .vbox 的 ADB 转发绑定在非本机地址，已忽略，不会自动连接。")

        # Never invent emulator-NNNN as paired_serial. That console serial is also used by
        # Android Studio AVDs and would hide a different device behind the same instance.
        paired = ""
        if explicit_port is not None and 1 <= explicit_port <= 65535:
            port = explicit_port
            serial = f"127.0.0.1:{port}"
            port_status = "confirmed"
            confidence = "high"
        else:
            port_num = 5555 + idx * 2
            if 1 <= port_num <= 65535:
                port = port_num
                serial = f"127.0.0.1:{port}"
                port_status = "candidate"
                confidence = "low" if adb_debug is False else "medium"
            else:
                port = None
                serial = ""
                port_status = "unknown"
                confidence = "low"
                lims.append("实例索引超出本地端口范围，未生成候选端口。")

        instances.append(
            EmulatorInstance(
                emulator_type=install.emulator_type,
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name=inst_name,
                display_name=display_name,
                instance_id=idx,
                adb_serial=serial,
                paired_serial=paired,
                adb_port=port,
                port_status=port_status,
                adb_candidates=list(install.adb_candidates),
                config_path=cfg_used or (str(vm_dir) if vm_dir else ""),
                installed=True,
                running=install.running,
                evidence=evidence,
                confidence=confidence,
                limitations=lims,
            )
        )
    return instances
