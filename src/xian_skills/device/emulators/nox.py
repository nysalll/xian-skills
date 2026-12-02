"""NoxPlayer (夜神模拟器 32-bit & 64-bit) discovery and VirtualBox instance parser."""

from __future__ import annotations

import os
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import (
    EmulatorInstall,
    EmulatorInstance,
    EmulatorSpec,
    is_loopback_bind_host,
)
from xian_skills.device.emulators.parsers import parse_vbox_adb_ports
from xian_skills.device.emulators.winreg_probe import (
    ProbeContext,
    dedupe_paths,
    parse_executable_from_command,
    query_uninstall_entries,
)

NOX_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="nox",
        brand="NoxPlayer",
        series="NoxPlayer (32-bit / Standard)",
        title="夜神模拟器 (NoxPlayer)",
        aliases=("noxplayer", "yeshen", "bignox", "nox32"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\BigNox\\VirtualBox [InstallDir]",
            "Windows 注册表 Uninstall (Nox)",
            "常见安装目录 Program Files (x86)\\Nox\\bin 或 Program Files\\Nox\\bin",
        ),
        main_executables=("Nox.exe",),
        manager_executables=("MultiPlayerManager.exe", "NoxConsole.exe"),
        adb_executables=("adb.exe", "nox_adb.exe"),
        instance_discovery="扫描 BignoxVMS/<instance>/<instance>.vbox",
        config_parser="VirtualBox XML Forwarding 解析 (guestport=5555 -> hostport)",
        port_discovery="直接从每个实例的 .vbox 转发规则提取真实端口 (如 62001 / 62025 / 62026 等，confirmed)",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实夜神模拟器环境实机验证。",
        references=(
            "https://www.yeshen.com/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=(
            "夜神自带 nox_adb.exe 可能与较新的标准 Android SDK adb 协议版本不同，建议优先复用已运行的 ADB 服务。",
            "尚未在真实夜神模拟器环境进行实机验证。",
        ),
    ),
    EmulatorSpec(
        id="nox64",
        brand="NoxPlayer",
        series="NoxPlayer (64-bit)",
        title="夜神模拟器 64 位版 (NoxPlayer64)",
        aliases=("noxplayer64", "yeshen64"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 Uninstall (Nox64)",
            "常见安装目录 Program Files\\Nox64\\bin 或 Nox64\\bin",
        ),
        main_executables=("Nox.exe",),
        manager_executables=("MultiPlayerManager.exe", "NoxConsole.exe"),
        adb_executables=("adb.exe", "nox_adb.exe"),
        instance_discovery="扫描 BignoxVMS/<instance>/<instance>.vbox",
        config_parser="VirtualBox XML Forwarding 解析 (guestport=5555 -> hostport)",
        port_discovery="直接从每个实例的 .vbox 转发规则提取真实端口 (confirmed)",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实夜神 64 位环境实机验证。",
        references=(
            "https://www.yeshen.com/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=(
            "夜神自带 nox_adb.exe 可能与外部 ADB 版本不一致，建议统一使用单套 ADB 服务。",
            "尚未在真实夜神模拟器环境进行实机验证。",
        ),
    ),
)

_NOX_SPEC_MAP = {s.id: s for s in NOX_SPECS}


def _normalize_nox_bin(candidate: Path, hint: str = "") -> tuple[str, Path] | None:
    """Resolve candidate path to `(emu_type, bin_dir)` containing `Nox.exe`."""
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if (curr / "Nox.exe").is_file():
            bin_dir = curr
            parent_name = bin_dir.parent.name.lower() if bin_dir.name.lower() == "bin" else bin_dir.name.lower()
            emu_type = "nox64" if ("nox64" in parent_name or "nox64" in hint.lower()) else "nox"
            return emu_type, bin_dir
        if (curr / "bin" / "Nox.exe").is_file():
            bin_dir = curr / "bin"
            emu_type = "nox64" if ("nox64" in curr.name.lower() or "nox64" in hint.lower()) else "nox"
            return emu_type, bin_dir
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def discover_nox_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str, str]] = []

    if ctx.explicit_emulator_path and ctx.explicit_emulator_type in {"auto", "", "nox", "nox64", "noxplayer", "yeshen"}:
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ctx.explicit_emulator_type, ""))

    for src, val in ctx.registry.query_across_views(r"SOFTWARE\BigNox\VirtualBox", "InstallDir"):
        if isinstance(val, str) and val.strip():
            candidates.append((Path(normalize_path_str(val)), src, "", ""))

    for src, info in query_uninstall_entries(ctx.registry, ("Nox", "Nox64")):
        ver = info.get("DisplayVersion") or ""
        hint = info.get("DisplayName") or src
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, hint, ver))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, hint, ver))

    known_rels = (
        ("Program Files/Nox/bin", "nox"),
        ("Program Files (x86)/Nox/bin", "nox"),
        ("Program Files/Nox64/bin", "nox64"),
        ("Program Files (x86)/Nox64/bin", "nox64"),
        ("Nox/bin", "nox"),
        ("Nox64/bin", "nox64"),
    )
    for drive in ctx.drives():
        for rel, hint in known_rels:
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", hint, ""))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() == "nox.exe":
            candidates.append((proc_exe, f"process:{proc_exe.name}", "", ""))

    grouped: dict[str, tuple[str, Path, list[str], str]] = {}
    for path, src, hint, ver in candidates:
        resolved = _normalize_nox_bin(path, hint)
        if resolved is None:
            continue
        emu_type, bin_dir = resolved
        try:
            norm = os.path.normcase(str(bin_dir.resolve()))
        except OSError:
            norm = os.path.normcase(str(bin_dir))
        if norm not in grouped:
            grouped[norm] = (emu_type, bin_dir, [src], ver)
        else:
            et, bd, srcs, ev = grouped[norm]
            if src not in srcs:
                srcs.append(src)
            grouped[norm] = (et, bd, srcs, ev or ver)

    installs: list[EmulatorInstall] = []
    for emu_type, bin_dir, srcs, ver in grouped.values():
        spec = _NOX_SPEC_MAP[emu_type]
        mgr_exe = next((str(bin_dir / n) for n in spec.manager_executables if (bin_dir / n).is_file()), "")
        adbs = [str(bin_dir / n) for n in spec.adb_executables if (bin_dir / n).is_file()]
        vms_dir = bin_dir / "BignoxVMS"
        if not vms_dir.is_dir() and (bin_dir.parent / "BignoxVMS").is_dir():
            vms_dir = bin_dir.parent / "BignoxVMS"
        installs.append(
            EmulatorInstall(
                emulator_type=emu_type,
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(bin_dir),
                data_dir=str(vms_dir) if vms_dir.is_dir() else "",
                main_executable=str(bin_dir / "Nox.exe"),
                manager_executable=mgr_exe,
                adb_candidates=[str(p) for p in dedupe_paths(adbs)],
                installed=True,
                running=ctx.is_dir_running(bin_dir.parent if bin_dir.name.lower() == "bin" else bin_dir),
                discovery_sources=srcs,
                confidence="high",
                limitations=list(spec.limitations),
            )
        )
    return installs


def discover_nox_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    bin_dir = Path(install.install_dir)
    vms_dir = Path(install.data_dir) if install.data_dir else (bin_dir / "BignoxVMS")
    if not vms_dir.is_dir():
        return []

    try:
        folders = sorted(p for p in vms_dir.iterdir() if p.is_dir())
    except OSError:
        return []

    instances: list[EmulatorInstance] = []
    for folder in folders:
        inst_name = folder.name
        try:
            vbox_files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".vbox")
        except OSError:
            vbox_files = []

        port: int | None = None
        cfg_path = ""
        display_name = inst_name
        lims = list(install.limitations)
        evidence = list(install.discovery_sources)

        for vf in vbox_files:
            parsed = parse_vbox_adb_ports(vf)
            if parsed["error"] and not parsed["ports"]:
                lims.append(parsed["error"])
            if parsed["vm_name"]:
                display_name = parsed["vm_name"]
            if parsed["ports"] and is_loopback_bind_host(parsed.get("host_ip")):
                port = parsed["ports"][0]
                cfg_path = str(vf)
                evidence.append(f"vbox:{vf}")
                break
            if parsed["ports"]:
                evidence.append(f"ignored_nonlocal_vbox:{vf}")
                lims.append("实例 .vbox 的 ADB 转发绑定在非本机地址，已忽略，不会自动连接。")

        if port is not None:
            serial = f"127.0.0.1:{port}"
            port_status = "confirmed"
            confidence = "high"
        elif inst_name.lower() in {"nox", "nox_0"}:
            port = 62001
            serial = "127.0.0.1:62001"
            port_status = "candidate"
            confidence = "low"
            evidence.append(f"vm_dir:{folder} (default candidate 62001)")
            lims.append("未在 .vbox 中读到显式 guestport=5555 转发，62001 仅为主实例默认候选端口。")
        else:
            serial = ""
            port_status = "unknown"
            confidence = "low"
            evidence.append(f"vm_dir:{folder} (no port forward found)")
            lims.append("未在多开实例 .vbox 中读到有效 ADB 端口转发配置。")

        instances.append(
            EmulatorInstance(
                emulator_type=install.emulator_type,
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name=inst_name,
                display_name=display_name,
                instance_id=inst_name,
                adb_serial=serial,
                adb_port=port,
                port_status=port_status,
                adb_candidates=list(install.adb_candidates),
                config_path=cfg_path or str(folder),
                installed=True,
                running=install.running,
                evidence=evidence,
                confidence=confidence,
                limitations=lims,
            )
        )
    return instances
