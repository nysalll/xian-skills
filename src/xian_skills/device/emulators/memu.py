"""MEmu (逍遥模拟器) discovery and `.memu` VirtualBox XML instance parser."""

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

MEMU_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="memu",
        brand="MEmu",
        series="MEmu Play (逍遥模拟器)",
        title="逍遥模拟器 (MEmu)",
        aliases=("memuplayer", "xiaoyao", "microvirt"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\Microvirt\\MEmu [InstallDir]",
            "Windows 注册表 Uninstall (MEmu)",
            "常见安装目录 Program Files\\Microvirt\\MEmu 或 Microvirt\\MEmu",
        ),
        main_executables=("MEmu.exe",),
        manager_executables=("MEmuConsole.exe", "memuc.exe"),
        adb_executables=("adb.exe",),
        instance_discovery="扫描 MemuHyperv VMs/<instance>/<instance>.memu",
        config_parser="VirtualBox/MEmu XML Forwarding 解析 (guestport=5555 -> hostport)",
        port_discovery="直接从每个实例的 .memu XML 转发规则提取真实端口（如 21503 / 21513 等，confirmed）",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实逍遥模拟器环境实机验证。",
        references=(
            "https://www.xyaz.cn/",
            "https://www.memuplay.com/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=("尚未在真实逍遥模拟器环境进行实机验证。",),
    ),
)


def _normalize_memu_root(candidate: Path) -> Path | None:
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if any((curr / n).is_file() for n in ("MEmu.exe", "MEmucoplayer.exe", "memuc.exe")):
            return curr
        if any((curr / "MEmu" / n).is_file() for n in ("MEmu.exe", "MEmucoplayer.exe", "memuc.exe")):
            return curr / "MEmu"
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def discover_memu_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str]] = []

    if ctx.explicit_emulator_path and ctx.explicit_emulator_type in {"auto", "", "memu", "memuplayer", "xiaoyao"}:
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ""))

    for subkey in (r"SOFTWARE\Microvirt\MEmu", r"SOFTWARE\MEmu"):
        for src, val in ctx.registry.query_across_views(subkey, "InstallDir"):
            if isinstance(val, str) and val.strip():
                candidates.append((Path(normalize_path_str(val)), src, ""))

    for src, info in query_uninstall_entries(ctx.registry, ("MEmu",)):
        ver = info.get("DisplayVersion") or ""
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, ver))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, ver))

    known_rels = (
        "Program Files/Microvirt/MEmu",
        "Program Files (x86)/Microvirt/MEmu",
        "Microvirt/MEmu",
        "ProgramFiles/Microvirt/MEmu",
    )
    for drive in ctx.drives():
        for rel in known_rels:
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", ""))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() in {"memu.exe", "memuconsole.exe"}:
            candidates.append((proc_exe, f"process:{proc_exe.name}", ""))

    grouped: dict[str, tuple[Path, list[str], str]] = {}
    for path, src, ver in candidates:
        root = _normalize_memu_root(path)
        if root is None:
            continue
        try:
            norm = os.path.normcase(str(root.resolve()))
        except OSError:
            norm = os.path.normcase(str(root))
        if norm not in grouped:
            grouped[norm] = (root, [src], ver)
        else:
            rt, srcs, ev = grouped[norm]
            if src not in srcs:
                srcs.append(src)
            grouped[norm] = (rt, srcs, ev or ver)

    spec = MEMU_SPECS[0]
    installs: list[EmulatorInstall] = []
    for root, srcs, ver in grouped.values():
        main_exe = str(root / "MEmu.exe") if (root / "MEmu.exe").is_file() else ""
        mgr_exe = next((str(root / n) for n in spec.manager_executables if (root / n).is_file()), "")
        adbs = [str(root / n) for n in spec.adb_executables if (root / n).is_file()]
        vms_dir = root / "MemuHyperv VMs"
        if not vms_dir.is_dir() and (root.parent / "MemuHyperv VMs").is_dir():
            vms_dir = root.parent / "MemuHyperv VMs"
        installs.append(
            EmulatorInstall(
                emulator_type="memu",
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(root),
                data_dir=str(vms_dir) if vms_dir.is_dir() else "",
                main_executable=main_exe,
                manager_executable=mgr_exe,
                adb_candidates=[str(p) for p in dedupe_paths(adbs)],
                installed=True,
                running=ctx.is_dir_running(root),
                discovery_sources=srcs,
                confidence="high",
                limitations=list(spec.limitations),
            )
        )
    return installs


def discover_memu_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    root = Path(install.install_dir)
    vms_dir = Path(install.data_dir) if install.data_dir else (root / "MemuHyperv VMs")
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
            memu_files = sorted(
                p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".memu", ".vbox"}
            )
        except OSError:
            memu_files = []

        port: int | None = None
        cfg_path = ""
        display_name = inst_name
        lims = list(install.limitations)
        evidence = list(install.discovery_sources)

        for mf in memu_files:
            parsed = parse_vbox_adb_ports(mf)
            if parsed["error"] and not parsed["ports"]:
                lims.append(parsed["error"])
            if parsed["vm_name"]:
                display_name = parsed["vm_name"]
            if parsed["ports"] and is_loopback_bind_host(parsed.get("host_ip")):
                port = parsed["ports"][0]
                cfg_path = str(mf)
                evidence.append(f"memu_xml:{mf}")
                break
            if parsed["ports"]:
                evidence.append(f"ignored_nonlocal_memu:{mf}")
                lims.append("实例 .memu 的 ADB 转发绑定在非本机地址，已忽略，不会自动连接。")

        if port is not None:
            serial = f"127.0.0.1:{port}"
            port_status = "confirmed"
            confidence = "high"
        elif inst_name.lower() in {"memu", "memu_0"}:
            port = 21503
            serial = "127.0.0.1:21503"
            port_status = "candidate"
            confidence = "low"
            evidence.append(f"vm_dir:{folder} (default candidate 21503)")
            lims.append("未在 .memu 中读到显式端口转发，21503 仅为主实例默认候选端口。")
        else:
            serial = ""
            port_status = "unknown"
            confidence = "low"
            evidence.append(f"vm_dir:{folder} (no port forward found)")
            lims.append("未在多开实例 .memu 配置文件中读到有效 ADB 端口转发。")

        instances.append(
            EmulatorInstance(
                emulator_type="memu",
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
