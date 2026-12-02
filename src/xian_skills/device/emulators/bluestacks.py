"""BlueStacks (蓝叠模拟器 4 / 5 / Hyper-V, International & China editions) adapter."""

from __future__ import annotations

import os
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import EmulatorInstall, EmulatorInstance, EmulatorSpec
from xian_skills.device.emulators.parsers import parse_bluestacks_conf
from xian_skills.device.emulators.winreg_probe import (
    HIVE_HKCU,
    HIVE_HKLM,
    VIEW_32,
    VIEW_64,
    VIEW_DEFAULT,
    ProbeContext,
    dedupe_paths,
    parse_executable_from_command,
    query_uninstall_entries,
)

BLUESTACKS_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="bluestacks5",
        brand="BlueStacks",
        series="BlueStacks 5 / 5 Hyper-V (Intl & CN)",
        title="蓝叠模拟器 5 / 5 Hyper-V（含国际版 BlueStacks_nxt 与国内版 BlueStacks_nxt_cn）",
        aliases=("bluestacks", "bs5", "bluestacks-5", "bluestacks5-hyperv", "bluestacks_nxt", "bluestacks_nxt_cn", "landie5", "landie"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\BlueStacks_nxt 与 SOFTWARE\\BlueStacks_nxt_cn [InstallDir / UserDefinedDir / DataDir]",
            "Windows 注册表 Uninstall (BlueStacks_nxt / BlueStacks_nxt_cn)",
            "常见安装目录 Program Files\\BlueStacks_nxt(_cn) 与 ProgramData\\BlueStacks_nxt(_cn)",
        ),
        main_executables=("HD-Player.exe", "Bluestacks.exe"),
        manager_executables=("HD-MultiInstanceManager.exe",),
        adb_executables=("HD-Adb.exe", "adb.exe"),
        instance_discovery="解析 UserDefinedDir/bluestacks.conf 中的 bst.instance.<name>.* 配置项",
        config_parser="专用键值解析器读取 bst.enable_adb_access、status.adb_port、adb_port 与 display_name",
        port_discovery="读取每个实例的 status.adb_port（兼容常规版与 Hyper-V 动态端口）；若 ADB 开关关闭则降级提示",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实 BlueStacks 5 / Hyper-V 环境实机验证。",
        references=(
            "https://support.bluestacks.com/",
            "https://www.bluestacks.cn/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=(
            "需在蓝叠『设置 -> 高级』中开启 Android 调试桥 (ADB)（即 bst.enable_adb_access=\"1\"）。",
            "BlueStacks 5 Hyper-V 每次启动实例可能动态更新 status.adb_port；未运行状态下读取到的是最近一次记录端口。",
        ),
    ),
    EmulatorSpec(
        id="bluestacks4",
        brand="BlueStacks",
        series="BlueStacks 4 (Intl & CN)",
        title="蓝叠模拟器 4（含国际版 BlueStacks 与国内版 BlueStacks_cn / BluestacksCN）",
        aliases=("bs4", "bluestacks-4", "bluestacks_cn", "bluestackscn"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\BlueStacks / SOFTWARE\\BlueStacks_cn / SOFTWARE\\BluestacksCN [InstallDir / DataDir]",
            "Windows 注册表 Uninstall (BlueStacks / BlueStacks_cn)",
            "常见安装目录 Program Files\\BlueStacks(_cn)",
        ),
        main_executables=("Bluestacks.exe", "HD-Player.exe", "BluestacksGP.exe"),
        manager_executables=("HD-MultiInstanceManager.exe", "bsconsole.exe"),
        adb_executables=("HD-Adb.exe", "Engine/ProgramFiles/HD-Adb.exe", "adb.exe"),
        instance_discovery="扫描 Engine/Android* 实例目录",
        config_parser="目录结构识别（BlueStacks 4 常规版不在静态配置保存固定多开端口）",
        port_discovery="常规版端口随启动动态递增，127.0.0.1:5555 仅作为默认候选端口 (candidate)",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实 BlueStacks 4 环境实机验证。",
        references=("https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",),
        limitations=(
            "BlueStacks 4 常规版多开端口在每次启动时动态变化，无法仅靠静态目录确认多实例端口，建议通过 adb devices 或 --device 指定。",
        ),
    ),
    EmulatorSpec(
        id="bluestacks4-hyperv",
        brand="BlueStacks",
        series="BlueStacks 4 Hyper-V",
        title="蓝叠模拟器 4 Hyper-V 版 (BlueStacks_bgp64_hyperv)",
        aliases=("bs4-hyperv", "bluestacks_bgp64_hyperv"),
        support_level="dedicated",
        install_discovery=(
            "Windows 注册表 SOFTWARE\\BlueStacks_bgp64_hyperv [InstallDir / DataDir]",
        ),
        main_executables=("Bluestacks.exe", "HD-Player.exe"),
        manager_executables=("HD-MultiInstanceManager.exe",),
        adb_executables=("HD-Adb.exe", "adb.exe"),
        instance_discovery="枚举注册表 SOFTWARE\\BlueStacks_bgp64_hyperv\\Guests\\<Instance>\\Config",
        config_parser="注册表实时端口键 BstAdbPort 读取",
        port_discovery="从注册表 Guests\\<Instance>\\Config[BstAdbPort] 读取动态端口",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在真实 BlueStacks 4 Hyper-V 环境实机验证。",
        references=("https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",),
        limitations=("动态端口由 Hyper-V Guest 启动时写入注册表，未运行时可能保持上次会话端口。",),
    ),
)

_BS_SPEC_MAP = {s.id: s for s in BLUESTACKS_SPECS}


def _classify_bs_dir(install_dir: Path, hint: str = "") -> str:
    combined = f"{install_dir.name} {hint}".lower()
    if "bgp64_hyperv" in combined or "bs4-hyperv" in combined or "bluestacks4-hyperv" in combined:
        return "bluestacks4-hyperv"
    if "nxt" in combined or "bs5" in combined or "bluestacks5" in combined or "bluestacks 5" in combined:
        return "bluestacks5"
    if "bs4" in combined or "bluestacks4" in combined or "bluestacks_cn" in combined or "bluestackscn" in combined:
        return "bluestacks4"
    # Distinguish BS5 vs BS4 by binaries if directory name is generic
    if (install_dir / "HD-Player.exe").is_file() and not (install_dir / "bsconsole.exe").is_file():
        return "bluestacks5"
    return "bluestacks4"


def _normalize_bs_root(candidate: Path, hint: str = "") -> tuple[str, Path] | None:
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if any((curr / exe).is_file() for exe in ("HD-Player.exe", "Bluestacks.exe", "BluestacksGP.exe")):
            return _classify_bs_dir(curr, hint), curr
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def _resolve_bs5_data_dir(install_dir: Path, explicit_data: Path | None, ctx: ProbeContext) -> Path | None:
    if explicit_data and (explicit_data / "bluestacks.conf").is_file():
        return explicit_data
    # If bluestacks.conf sits directly in install_dir or parent
    for cand in (install_dir, install_dir.parent):
        if (cand / "bluestacks.conf").is_file():
            return cand
    pdata = ctx.programdata_dir()
    is_cn = "_cn" in install_dir.name.lower()
    dir_names = ("BlueStacks_nxt_cn", "BlueStacks_nxt") if is_cn else ("BlueStacks_nxt", "BlueStacks_nxt_cn")
    if pdata:
        for dname in dir_names:
            cand = pdata / dname
            if (cand / "bluestacks.conf").is_file() or cand.is_dir():
                return cand
    for drive in ctx.drives():
        for dname in dir_names:
            cand = drive / "ProgramData" / dname
            if (cand / "bluestacks.conf").is_file():
                return cand
    return explicit_data


def discover_bluestacks_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str, str, Path | None]] = []

    if ctx.explicit_emulator_path and (
        ctx.explicit_emulator_type in {
            "auto",
            "",
            "bluestacks",
            "bluestacks5",
            "bluestacks4",
            "bluestacks4-hyperv",
            "bs5",
            "bs4",
        }
    ):
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ctx.explicit_emulator_type, "", None))

    reg_specs = (
        (r"SOFTWARE\BlueStacks_nxt", "bluestacks5"),
        (r"SOFTWARE\BlueStacks_nxt_cn", "bluestacks5"),
        (r"SOFTWARE\BlueStacks_bgp64_hyperv", "bluestacks4-hyperv"),
        (r"SOFTWARE\BlueStacks", "bluestacks4"),
        (r"SOFTWARE\BlueStacks_cn", "bluestacks4"),
        (r"SOFTWARE\BluestacksCN", "bluestacks4"),
    )
    for subkey, hint in reg_specs:
        user_dirs = ctx.registry.query_across_views(subkey, "UserDefinedDir")
        if not user_dirs:
            user_dirs = ctx.registry.query_across_views(subkey, "DataDir")
        data_dir = Path(normalize_path_str(user_dirs[0][1])) if user_dirs else None
        ver_hits = ctx.registry.query_across_views(subkey, "Version")
        ver = str(ver_hits[0][1]).strip() if ver_hits else ""
        for src, val in ctx.registry.query_across_views(subkey, "InstallDir"):
            if isinstance(val, str) and val.strip():
                candidates.append((Path(normalize_path_str(val)), src, hint, ver, data_dir))

    uninst = query_uninstall_entries(
        ctx.registry,
        ("BlueStacks_nxt", "BlueStacks_nxt_cn", "BlueStacks", "BlueStacks_cn", "BluestacksCN", "BlueStacks_bgp64_hyperv"),
    )
    for src, info in uninst:
        ver = info.get("DisplayVersion") or ""
        hint = f"{src} {info.get('DisplayName', '')}"
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, hint, ver, None))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, hint, ver, None))

    known_rels = (
        ("Program Files/BlueStacks_nxt", "bluestacks5"),
        ("Program Files/BlueStacks_nxt_cn", "bluestacks5"),
        ("Program Files/BlueStacks", "bluestacks4"),
        ("Program Files/BlueStacks_cn", "bluestacks4"),
        ("Program Files (x86)/BluestacksCN", "bluestacks4"),
        ("Program Files/BlueStacks_bgp64_hyperv", "bluestacks4-hyperv"),
    )
    for drive in ctx.drives():
        for rel, hint in known_rels:
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", hint, "", None))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() in {"hd-player.exe", "bluestacks.exe", "bluestacksgp.exe"}:
            candidates.append((proc_exe, f"process:{proc_exe.name}", "", "", None))

    grouped: dict[str, tuple[str, Path, list[str], str, Path | None]] = {}
    for path, src, hint, ver, ddir in candidates:
        resolved = _normalize_bs_root(path, hint)
        if resolved is None:
            continue
        emu_type, root = resolved
        try:
            norm = os.path.normcase(str(root.resolve()))
        except OSError:
            norm = os.path.normcase(str(root))
        if norm not in grouped:
            grouped[norm] = (emu_type, root, [src], ver, ddir)
        else:
            et, rt, srcs, ev, ed = grouped[norm]
            # Preserve more specific hyperv classification if discovered via hyperv registry
            final_type = "bluestacks4-hyperv" if "hyperv" in (et, emu_type) else et
            if src not in srcs:
                srcs.append(src)
            grouped[norm] = (final_type, rt, srcs, ev or ver, ed or ddir)

    installs: list[EmulatorInstall] = []
    for emu_type, root, srcs, ver, ddir in grouped.values():
        spec = _BS_SPEC_MAP[emu_type]
        if emu_type == "bluestacks5":
            resolved_data = _resolve_bs5_data_dir(root, ddir, ctx)
        else:
            resolved_data = ddir if (ddir and ddir.is_dir()) else (
                root / "Engine" / "ProgramData" if (root / "Engine" / "ProgramData").is_dir() else None
            )
        main_exe = next((str(root / n) for n in spec.main_executables if (root / n).is_file()), "")
        mgr_exe = next((str(root / n) for n in spec.manager_executables if (root / n).is_file()), "")
        adbs = [str(root / n) for n in spec.adb_executables if (root / n).is_file()]
        installs.append(
            EmulatorInstall(
                emulator_type=emu_type,
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(root),
                data_dir=str(resolved_data) if resolved_data else "",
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


def discover_bluestacks_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    if install.emulator_type == "bluestacks5":
        return _discover_bs5_instances(install)
    if install.emulator_type == "bluestacks4-hyperv":
        return _discover_bs4_hyperv_instances(install, ctx)
    return _discover_bs4_instances(install)


def _discover_bs5_instances(install: EmulatorInstall) -> list[EmulatorInstance]:
    if not install.data_dir:
        return []
    conf_path = Path(install.data_dir) / "bluestacks.conf"
    if not conf_path.is_file():
        return []
    parsed = parse_bluestacks_conf(conf_path)
    global_adb = parsed["global_adb_enabled"]
    instances: list[EmulatorInstance] = []

    for inst_name in sorted(parsed["instances"]):
        item = parsed["instances"][inst_name]
        port = item["status_adb_port"] or item["static_adb_port"]
        inst_adb = item["enable_adb"]
        adb_disabled = (global_adb is False and inst_adb is not True) or (inst_adb is False)
        lims = list(install.limitations)
        if parsed["error"]:
            lims.append(parsed["error"])
        if adb_disabled:
            lims.append("bluestacks.conf 显示 ADB 开关当前未启用，需在蓝叠『设置 -> 高级』开启 Android 调试桥。")

        if port is not None:
            serial = f"127.0.0.1:{port}"
            # If ADB switch is explicitly off, treat port as candidate rather than active confirmed endpoint
            if adb_disabled:
                port_status = "candidate"
                confidence = "low"
            elif item["status_adb_port"] is not None:
                port_status = "confirmed"
                confidence = "high"
            else:
                port_status = "candidate"
                confidence = "medium"
        else:
            serial = ""
            port_status = "unknown"
            confidence = "low"
            lims.append("bluestacks.conf 中未找到该实例的有效 adb_port。")

        instances.append(
            EmulatorInstance(
                emulator_type="bluestacks5",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name=inst_name,
                display_name=item["display_name"] or inst_name,
                instance_id=inst_name,
                adb_serial=serial,
                adb_port=port,
                port_status=port_status,
                adb_candidates=list(install.adb_candidates),
                config_path=str(conf_path),
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, f"bluestacks.conf:{conf_path}"],
                confidence=confidence,
                limitations=lims,
            )
        )
    return instances


def _discover_bs4_hyperv_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    guests_base = r"SOFTWARE\BlueStacks_bgp64_hyperv\Guests"
    guest_names: list[str] = []
    for hive in (HIVE_HKLM, HIVE_HKCU):
        for view in (VIEW_64, VIEW_32, VIEW_DEFAULT):
            for name in ctx.registry.list_subkeys(hive, guests_base, view=view):
                if name not in guest_names:
                    guest_names.append(name)

    instances: list[EmulatorInstance] = []
    for gname in sorted(guest_names):
        cfg_sub = rf"{guests_base}\{gname}\Config"
        hits = ctx.registry.query_across_views(cfg_sub, "BstAdbPort")
        port: int | None = None
        src_note = ""
        if hits:
            src_note, raw_port = hits[0]
            if isinstance(raw_port, int) and 1 <= raw_port <= 65535:
                port = raw_port
            elif isinstance(raw_port, str) and raw_port.strip().isdigit():
                val = int(raw_port.strip())
                if 1 <= val <= 65535:
                    port = val

        serial = f"127.0.0.1:{port}" if port is not None else ""
        port_status = "confirmed" if port is not None else "unknown"
        instances.append(
            EmulatorInstance(
                emulator_type="bluestacks4-hyperv",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name=gname,
                display_name=gname,
                instance_id=gname,
                adb_serial=serial,
                adb_port=port,
                port_status=port_status,
                adb_candidates=list(install.adb_candidates),
                config_path=src_note,
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, *( [src_note] if src_note else [] )],
                confidence="high" if port is not None else "low",
                limitations=list(install.limitations),
            )
        )
    return instances


def _discover_bs4_instances(install: EmulatorInstall) -> list[EmulatorInstance]:
    root = Path(install.install_dir)
    engine_dirs = []
    if install.data_dir:
        d = Path(install.data_dir)
        engine_dirs.extend([d / "Engine", d])
    engine_dirs.append(root / "Engine" / "ProgramData" / "Engine")

    vm_names: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for ed in engine_dirs:
        if not ed.is_dir():
            continue
        try:
            for child in sorted(ed.iterdir()):
                if child.is_dir() and child.name.lower().startswith("android") and child.name.lower() not in seen:
                    seen.add(child.name.lower())
                    vm_names.append((child.name, child))
        except OSError:
            continue

    if not vm_names:
        return [
            EmulatorInstance(
                emulator_type="bluestacks4",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name="Android",
                display_name="BlueStacks 4 默认实例",
                instance_id="Android",
                adb_serial="127.0.0.1:5555",
                adb_port=5555,
                port_status="candidate",
                adb_candidates=list(install.adb_candidates),
                config_path="",
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, "default_candidate:5555"],
                confidence="low",
                limitations=list(install.limitations),
            )
        ]

    instances: list[EmulatorInstance] = []
    for idx, (name, folder) in enumerate(vm_names):
        # BS4 regular assigns dynamic ports at launch; only default Android gets 5555 candidate
        port = 5555 if idx == 0 else None
        serial = "127.0.0.1:5555" if port else ""
        p_status = "candidate" if port else "unknown"
        instances.append(
            EmulatorInstance(
                emulator_type="bluestacks4",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name=name,
                display_name=name,
                instance_id=name,
                adb_serial=serial,
                adb_port=port,
                port_status=p_status,
                adb_candidates=list(install.adb_candidates),
                config_path=str(folder),
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, f"engine_dir:{folder}"],
                confidence="low",
                limitations=list(install.limitations),
            )
        )
    return instances
