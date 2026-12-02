"""NetEase MuMu Emulator family adapter (MuMu 12 v3/v4/v5, MuMu X, legacy MuMu 6)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import EmulatorInstall, EmulatorInstance, EmulatorSpec
from xian_skills.device.emulators.parsers import parse_mumu_instance_dir, read_text_tolerant
from xian_skills.device.emulators.winreg_probe import (
    ProbeContext,
    dedupe_paths,
    parse_executable_from_command,
    query_uninstall_entries,
)

MUMU_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="mumu12",
        brand="NetEase MuMu",
        series="MuMu 12",
        title="网易 MuMu 模拟器 12（含 3.x / 4.x / 5.x 及国际版）",
        aliases=("mumu", "mumu-12", "mumuplayer12", "mumuplayer-12", "mumunx"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 Uninstall (MuMuPlayer-12.0 / MuMu Player 12.0 / MuMuPlayerGlobal-12.0)",
            "常见安装目录 Program Files\\Netease\\MuMu Player 12 或 MuMuPlayer-12.0",
        ),
        main_executables=("shell/MuMuPlayer.exe", "nx_main/MuMuNxMain.exe", "nx_device/12.0/shell/MuMuNxDevice.exe"),
        manager_executables=("shell/MuMuManager.exe", "nx_main/MuMuManager.exe", "shell/MuMuMultiPlayer.exe"),
        adb_executables=("nx_main/adb.exe", "shell/adb.exe", "vmonitor/bin/adb_server.exe"),
        instance_discovery="扫描安装根目录下 vms/MuMuPlayer-12.0-<N> 等实例目录及用户目录 Netease 配置",
        config_parser="解析 configs/vm_config.json、extra_config.json、customer_config.json 及 *.nemu XML",
        port_discovery="优先读取实例配置中的真实转发端口 (confirmed)；缺失转发项时按 16384 + 32*N 生成候选端口 (candidate)",
        synthetic_tested=True,
        real_device_verified=True,
        verification_note=(
            "历史真机记录只覆盖改造前的 MuMu 12 基准环境。"
            "本次重构后的安装发现、多实例解析和端口关联只经过合成测试，不能视为已经重新完成真机验证。"
        ),
        references=(
            "https://mumu.163.com/help/",
            "https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",
        ),
        limitations=(
            "若开启 MuMu 网络桥接模式，本地回环端口可能变化或无法通过默认回环地址直连。",
            "端口被其他程序占用时 MuMu 12 可能动态偏移端口，需以运行时配置或 adb devices 为准。",
        ),
    ),
    EmulatorSpec(
        id="mumux",
        brand="NetEase MuMu",
        series="MuMu X",
        title="网易 MuMu 模拟器 X (nemu9)",
        aliases=("mumu-x", "mumuplayerx", "nemu9"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 Uninstall (Nemu9)",
            "常见安装目录 Program Files\\MuMu9 / Netease\\MuMu9",
        ),
        main_executables=("emulator/nemu9/EmulatorShell/NemuPlayer.exe", "EmulatorShell/NemuPlayer.exe"),
        manager_executables=("emulator/nemu9/EmulatorShell/NemuMultiPlayer.exe", "EmulatorShell/NemuMultiPlayer.exe"),
        adb_executables=(
            "emulator/nemu9/EmulatorShell/adb.exe",
            "emulator/nemu9/vmonitor/bin/adb_server.exe",
            "EmulatorShell/adb.exe",
            "vmonitor/bin/adb_server.exe",
        ),
        instance_discovery="扫描 emulator/nemu9/vms/<name>/*.nemu 虚拟机配置",
        config_parser="VirtualBox/Nemu XML Forwarding 解析 (guestport=5555)",
        port_discovery="从 .nemu XML 提取每个实例的真实 hostport (confirmed)",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成配置测试，尚未在真实 MuMu X 环境实机验证。",
        references=("https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",),
        limitations=("属于旧世代过渡产品线，尚未进行真机验证。",),
    ),
    EmulatorSpec(
        id="mumu6",
        brand="NetEase MuMu",
        series="MuMu 6 (Legacy)",
        title="网易旧版 MuMu 模拟器 (nemu / MuMu 6)",
        aliases=("mumu-6", "mumuplayer6", "nemu", "mumu-legacy"),
        support_level="dedicated",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 Uninstall (Nemu / MuMuPlayer)",
            "常见安装目录 Program Files\\MuMu / Netease\\MuMu",
        ),
        main_executables=("emulator/nemu/EmulatorShell/NemuPlayer.exe", "EmulatorShell/NemuPlayer.exe"),
        manager_executables=("emulator/nemu/EmulatorShell/NemuMultiPlayer.exe", "EmulatorShell/NemuMultiPlayer.exe"),
        adb_executables=(
            "emulator/nemu/EmulatorShell/adb.exe",
            "emulator/nemu/vmonitor/bin/adb_server.exe",
            "EmulatorShell/adb.exe",
            "vmonitor/bin/adb_server.exe",
        ),
        instance_discovery="检查 vms/*.nemu 或单实例默认结构",
        config_parser="优先解析 .nemu XML；无多开目录时回退单实例默认候选端口 7555",
        port_discovery="存在 .nemu 转发时为 confirmed，否则 127.0.0.1:7555 标为 candidate",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已完成代码适配与合成测试，尚未在旧版 MuMu 6 环境实机验证。",
        references=("https://github.com/LmeSzinc/AzurLaneAutoScript (reference design)",),
        limitations=("旧版单实例默认候选端口为 7555，Android 版本较低，尚未真机验证。",),
    ),
)

_MUMU12_ID_PATTERNS = (
    re.compile(r"^MuMuPlayer(?:Global)?-12\.0-(\d+)$", re.I),
    re.compile(r"^MuMuPlayer(?:Global)?-15\.0-(\d+)$", re.I),
    re.compile(r"^YXArkNights-12\.0-(\d+)$", re.I),
    re.compile(r"^MuMuPlayer-(\d+)$", re.I),
)


def parse_mumu12_instance_index(name: str) -> int | None:
    for pat in _MUMU12_ID_PATTERNS:
        m = pat.match((name or "").strip())
        if m:
            idx = int(m.group(1))
            if 0 <= idx <= 128:
                return idx
    return None


def _normalize_mumu_root(candidate: Path) -> tuple[str, Path] | None:
    """Resolve a candidate file or folder into `(emulator_type, install_root)` if valid files exist."""
    p = candidate
    if p.is_file():
        p = p.parent

    # Walk up at most 4 levels to find a recognizable MuMu installation root with real binaries
    curr = p
    for _ in range(5):
        # MuMu 12 v5.0+ layout (`nx_main/MuMuNxMain.exe` or `nx_main/MuMuManager.exe`)
        if (curr / "nx_main" / "MuMuNxMain.exe").is_file() or (curr / "nx_main" / "MuMuManager.exe").is_file():
            return "mumu12", curr
        # MuMu 12 v3/v4 layout (`shell/MuMuPlayer.exe` or `shell/MuMuManager.exe`)
        if (curr / "shell" / "MuMuPlayer.exe").is_file() or (curr / "shell" / "MuMuManager.exe").is_file():
            return "mumu12", curr
        # MuMu X layout (`emulator/nemu9/EmulatorShell/NemuPlayer.exe` or `nemu9/EmulatorShell/NemuPlayer.exe`)
        if (curr / "emulator" / "nemu9" / "EmulatorShell" / "NemuPlayer.exe").is_file():
            return "mumux", curr / "emulator" / "nemu9"
        if curr.name.lower() == "nemu9" and (curr / "EmulatorShell" / "NemuPlayer.exe").is_file():
            return "mumux", curr
        # MuMu 6 layout (`emulator/nemu/EmulatorShell/NemuPlayer.exe` or `nemu/EmulatorShell/NemuPlayer.exe`)
        if (curr / "emulator" / "nemu" / "EmulatorShell" / "NemuPlayer.exe").is_file():
            return "mumu6", curr / "emulator" / "nemu"
        if curr.name.lower() == "nemu" and (curr / "EmulatorShell" / "NemuPlayer.exe").is_file():
            return "mumu6", curr
        # Generic EmulatorShell directly under curr
        if (curr / "EmulatorShell" / "NemuPlayer.exe").is_file():
            kind = "mumux" if "9" in curr.name.lower() else "mumu6"
            return kind, curr
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def _collect_mumu_adbs(emu_type: str, root: Path) -> list[str]:
    rels: tuple[str, ...]
    if emu_type == "mumu12":
        rels = (
            "nx_main/adb.exe",
            "shell/adb.exe",
            "nx_device/12.0/shell/adb.exe",
            "vmonitor/bin/adb_server.exe",
        )
    else:
        rels = (
            "EmulatorShell/adb.exe",
            "vmonitor/bin/adb_server.exe",
        )
    found: list[Path] = []
    for rel in rels:
        cand = root / rel
        if cand.is_file():
            found.append(cand)
    return [str(p) for p in dedupe_paths(found)]


def _build_mumu_install(emu_type: str, root: Path, sources: list[str], ctx: ProbeContext, version: str = "") -> EmulatorInstall:
    spec = {s.id: s for s in MUMU_SPECS}[emu_type]
    main_exe = ""
    for rel in spec.main_executables:
        # Handle relative paths for normalized nemu/nemu9 roots
        short_rel = rel.split("emulator/nemu9/", 1)[-1].split("emulator/nemu/", 1)[-1]
        for r in (rel, short_rel):
            if (root / r).is_file():
                main_exe = str(root / r)
                break
        if main_exe:
            break

    mgr_exe = ""
    for rel in spec.manager_executables:
        short_rel = rel.split("emulator/nemu9/", 1)[-1].split("emulator/nemu/", 1)[-1]
        for r in (rel, short_rel):
            if (root / r).is_file():
                mgr_exe = str(root / r)
                break
        if mgr_exe:
            break

    vms_dir = root / "vms"
    return EmulatorInstall(
        emulator_type=emu_type,
        brand=spec.brand,
        title=spec.title,
        version=version,
        install_dir=str(root),
        data_dir=str(vms_dir) if vms_dir.is_dir() else "",
        main_executable=main_exe,
        manager_executable=mgr_exe,
        adb_candidates=_collect_mumu_adbs(emu_type, root),
        installed=True,
        running=ctx.is_dir_running(root),
        discovery_sources=sources,
        confidence="high",
        limitations=list(spec.limitations),
    )


def discover_mumu_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str]] = []  # (path, source, version)

    # 1. Explicit user path
    if ctx.explicit_emulator_path and ctx.explicit_emulator_type in {"auto", "", "mumu", "mumu12", "mumux", "mumu6"}:
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ""))

    # 2. Official / standard Uninstall registry entries
    reg_entries = query_uninstall_entries(
        ctx.registry,
        (
            "MuMuPlayer-12.0",
            "MuMu Player 12.0",
            "MuMuPlayerGlobal-12.0",
            "MuMuPlayer",
            "Nemu9",
            "Nemu",
        ),
    )
    for src, info in reg_entries:
        ver = info.get("DisplayVersion") or ""
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, ver))
        for exe_key in ("DisplayIcon", "UninstallString"):
            if info.get(exe_key):
                exe_path = parse_executable_from_command(info[exe_key])
                if exe_path:
                    candidates.append((Path(exe_path), src, ver))

    # 3. Direct Netease registry keys
    for subkey in (
        r"SOFTWARE\Netease\MuMuPlayer-12.0",
        r"SOFTWARE\NetEase\MuMuPlayer-12.0",
        r"SOFTWARE\Netease\Nemu",
    ):
        for src, val in ctx.registry.query_across_views(subkey, "InstallDir"):
            if isinstance(val, str) and val.strip():
                candidates.append((Path(normalize_path_str(val)), src, ""))

    # 4. Fixed known directory locations across drives (no recursive drive scan)
    rel_dirs = (
        "Program Files/Netease/MuMu Player 12",
        "Program Files/NetEase/MuMu Player 12",
        "Program Files/Netease/MuMuPlayer-12.0",
        "Program Files/NetEase/MuMuPlayer-12.0",
        "Program Files/Netease/MuMuPlayerGlobal-12.0",
        "Program Files/MuMu Player 12",
        "Program Files/MuMuPlayer-12.0",
        "Program Files/Netease/MuMu9",
        "Program Files/MuMu9",
        "Program Files/Netease/MuMu",
        "Program Files/MuMu",
        "MuMu Player 12",
        "MuMuPlayer-12.0",
    )
    for drive in ctx.drives():
        for rel in rel_dirs:
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", ""))

    # 5. Running process executables
    for proc_exe in ctx.running_paths():
        low = proc_exe.name.lower()
        if low in {"mumuplayer.exe", "mumunxmain.exe", "mumunxdevice.exe", "nemuplayer.exe"}:
            candidates.append((proc_exe, f"process:{proc_exe.name}", ""))

    # Deduplicate by normalized root
    grouped: dict[str, tuple[str, Path, list[str], str]] = {}
    for cand_path, source, ver in candidates:
        resolved = _normalize_mumu_root(cand_path)
        if resolved is None:
            continue
        emu_type, root = resolved
        try:
            norm_key = os.path.normcase(str(root.resolve()))
        except OSError:
            norm_key = os.path.normcase(str(root))
        if norm_key not in grouped:
            grouped[norm_key] = (emu_type, root, [source], ver)
        else:
            existing_type, existing_root, srcs, existing_ver = grouped[norm_key]
            if source not in srcs:
                srcs.append(source)
            if not existing_ver and ver:
                grouped[norm_key] = (existing_type, existing_root, srcs, ver)

    return [
        _build_mumu_install(emu_type, root, srcs, ctx, ver)
        for emu_type, root, srcs, ver in grouped.values()
    ]


def discover_mumu_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    root = Path(install.install_dir)
    vms_dir = root / "vms"
    instances: list[EmulatorInstance] = []

    if vms_dir.is_dir():
        try:
            vm_folders = sorted(p for p in vms_dir.iterdir() if p.is_dir())
        except OSError:
            vm_folders = []

        for folder in vm_folders:
            parsed = parse_mumu_instance_dir(folder)
            folder_name = folder.name
            idx = parse_mumu12_instance_index(folder_name) if install.emulator_type == "mumu12" else None
            port = parsed["port"]
            port_status = "unknown"
            serial = ""
            confidence = "low"
            evidence = list(install.discovery_sources)
            lims = list(install.limitations)

            for err_msg in parsed["errors"]:
                lims.append(err_msg)
            if parsed["network_bridge"]:
                lims.append("实例配置开启了网络桥接 (network_bridge_opened=true)，本地回环连接可能受影响。")

            if port is not None:
                serial = f"127.0.0.1:{port}"
                port_status = "confirmed"
                confidence = "high"
                evidence.append(f"config:{parsed['config_path']}")
            elif install.emulator_type == "mumu12" and idx is not None:
                # Candidate port fallback for MuMu 12 instances whose config has not written forward port yet
                port = 16384 + 32 * idx
                serial = f"127.0.0.1:{port}"
                port_status = "candidate"
                confidence = "medium"
                evidence.append(f"instance_dir:{folder} (candidate formula 16384+32*{idx})")
                lims.append("未在实例配置中读到显式 ADB 端口转发，当前端口为基于实例索引的候选值。")
            else:
                evidence.append(f"instance_dir:{folder} (no adb port found)")

            instances.append(
                EmulatorInstance(
                    emulator_type=install.emulator_type,
                    brand=install.brand,
                    title=install.title,
                    emulator_version=install.version,
                    install_dir=install.install_dir,
                    instance_name=folder_name,
                    display_name=parsed["display_name"] or folder_name,
                    instance_id=idx if idx is not None else folder_name,
                    adb_serial=serial,
                    adb_port=port,
                    port_status=port_status,
                    adb_candidates=list(install.adb_candidates),
                    config_path=parsed["config_path"] or str(folder),
                    installed=True,
                    running=install.running,
                    evidence=evidence,
                    confidence=confidence,
                    limitations=lims,
                )
            )

    if not instances and install.emulator_type == "mumu6":
        instances.append(
            EmulatorInstance(
                emulator_type="mumu6",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name="default",
                display_name="MuMu 默认实例",
                instance_id=0,
                adb_serial="127.0.0.1:7555",
                adb_port=7555,
                port_status="candidate",
                adb_candidates=list(install.adb_candidates),
                config_path="",
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, "default_candidate:7555"],
                confidence="medium",
                limitations=[*install.limitations, "未发现多开配置目录，7555 为旧版 MuMu 默认候选端口。"],
            )
        )
    return instances


def discover_appdata_mumu_endpoints(ctx: ProbeContext) -> list[dict]:
    """Backward-compatible scan of `%APPDATA%\\Netease` / `%LOCALAPPDATA%\\Netease` MuMu configs."""
    roots: list[Path] = []
    for base in (ctx.appdata_dir(), ctx.localappdata_dir()):
        if base is not None:
            roots.extend([base / "Netease", base / "NetEase"])

    files: list[Path] = []

    def _walk(curr: Path, depth: int = 0) -> None:
        if depth > 6 or len(files) >= 200 or not curr.is_dir():
            return
        try:
            children = sorted(curr.iterdir())
        except OSError:
            return
        for child in children:
            if len(files) >= 200:
                return
            if child.is_file() and child.suffix.lower() in {".json", ".ini", ".cfg", ".txt", ".nemu"}:
                low = child.name.lower()
                if child.suffix.lower() == ".nemu" or any(
                    tok in low for tok in ("config", "vm_", "adb", "customer", "setting", "extra")
                ):
                    files.append(child)
            elif child.is_dir():
                low = child.name.lower()
                if depth == 0 or any(tok in low for tok in ("mumu", "nemu", "vms", "config", "netease")):
                    _walk(child, depth + 1)

    for r in dedupe_paths(roots):
        _walk(r)

    endpoints: list[dict] = []
    seen: set[str] = set()
    port_keys = {"adb_port", "adbport", "adb_host_port"}

    def _collect_json_ports(node) -> set[int]:
        out: set[int] = set()
        if isinstance(node, dict):
            # Support nested vm.nat.port_forward.adb.host_port as well as *_adb_port
            if "vm" in node and isinstance(node.get("vm"), dict):
                pf = ((node["vm"].get("nat") or {}).get("port_forward") or {}).get("adb")
                if isinstance(pf, dict):
                    hp = pf.get("host_port")
                    if isinstance(hp, int) or (isinstance(hp, str) and hp.isdigit()):
                        out.add(int(hp))
            for k, v in node.items():
                low = str(k).lower()
                if low in port_keys or low.endswith("adb_port"):
                    if isinstance(v, int):
                        out.add(v)
                    elif isinstance(v, str) and v.isdigit():
                        out.add(int(v))
                else:
                    out.update(_collect_json_ports(v))
        elif isinstance(node, list):
            for item in node:
                out.update(_collect_json_ports(item))
        return out

    for fpath in files:
        text, _err = read_text_tolerant(fpath)
        if not text:
            continue
        ports: list[int] = []
        if fpath.suffix.lower() == ".json":
            try:
                ports = sorted(_collect_json_ports(json.loads(text)))
            except json.JSONDecodeError:
                ports = []
        else:
            ports = sorted({int(n) for n in re.findall(r"adb[_\-]?port\D{0,8}(\d{2,5})", text, re.I)})
        for p in ports:
            if not (1 <= p <= 65535):
                continue
            serial = f"127.0.0.1:{p}"
            if serial in seen:
                continue
            seen.add(serial)
            endpoints.append(
                {
                    "serial": serial,
                    "source": str(fpath),
                    "port": p,
                    "port_status": "confirmed",
                    "emulator_type": "mumu12",
                }
            )
    return endpoints
