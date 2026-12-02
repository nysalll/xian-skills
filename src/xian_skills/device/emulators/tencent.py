"""Tencent Android runtime environments on Windows (GameLoop / TxGameAssistant & MyApp PC / Androws).

Note:
- These products are not native ALAS emulator classes and have stricter multi-instance/ADB limits.
- We implement read-only installation & bundled ADB discovery based on documented registry keys,
  expose documented loopback ports strictly as `candidate` endpoints (never auto-probed blindly),
  and never attempt to bypass emulator security checks.
"""

from __future__ import annotations

import os
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import EmulatorInstall, EmulatorInstance, EmulatorSpec
from xian_skills.device.emulators.winreg_probe import (
    ProbeContext,
    dedupe_paths,
    parse_executable_from_command,
    query_uninstall_entries,
)

TENCENT_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="gameloop",
        brand="Tencent",
        series="GameLoop / 腾讯手游助手",
        title="腾讯手游助手 (GameLoop / TxGameAssistant)",
        aliases=("txgameassistant", "tencent-gameloop", "syzs"),
        support_level="install-and-adb",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\Tencent\\MobileGamePC\\UI [InstallPath] 与 AppMarket [InstallPath]",
            "Windows 注册表 Uninstall (TxGameAssistant / MobileGamePC)",
            "常见安装目录 Program Files\\TxGameAssistant",
        ),
        main_executables=("ui/AndroidEmulator.exe", "ui/AndroidEmulatorEx.exe", "ui/aow_exe.exe", "AndroidEmulator.exe"),
        manager_executables=("AppMarket/AppMarket.exe",),
        adb_executables=("ui/adb.exe", "adb.exe"),
        instance_discovery="不提供公开的多开实例独立配置文件结构；识别单运行引擎候选端点",
        config_parser="无品牌专用多实例静态端口配置文件，仅做安装与自带 ADB 发现",
        port_discovery="候选端口 127.0.0.1:5555（傲引擎 AOW）与 127.0.0.1:5655（标准 VDI 引擎），均为 candidate",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已实现安装路径与自带 ADB 发现及合成测试；尚未进行真机验证，建议通过标准 ADB 手动确认端口。",
        references=(
            "https://syzs.qq.com/",
        ),
        limitations=(
            "需在模拟器设置中开启 ADB 调试后才会监听本地 5555/5655 端口。",
            "自带 ui\\adb.exe 协议版本可能较旧，与新版 Platform-Tools 混用易冲突，优先复用已有 ADB 服务。",
            "AOW 引擎采用虚拟化文件映射且通常不开放标准 Root/tcpdump，抓包等高权限功能可能不可用。",
        ),
    ),
    EmulatorSpec(
        id="tencent-myapp",
        brand="Tencent",
        series="腾讯应用宝电脑版 (Androws 5.10.56+)",
        title="腾讯应用宝电脑版 (Tencent MyApp PC / Androws)",
        aliases=("androws", "myapp", "pcyyb", "yyb"),
        support_level="install-and-adb",
        install_discovery=(
            "用户配置 emulator_path",
            "Windows 注册表 SOFTWARE\\Tencent\\Androws [InstallPath] 与 Androws\\Androws [Version]",
            "常见安装目录 Program Files\\Tencent\\Androws",
        ),
        main_executables=("Androws.exe",),
        manager_executables=(),
        adb_executables=("Application/<Version>/adb.exe", "adb.exe"),
        instance_discovery="单引擎环境，无独立多开实例配置文件",
        config_parser="通过注册表版本键定位 Application\\<Version>\\adb.exe",
        port_discovery="5.10.56+ 开启开发者模式后固定候选地址 127.0.0.1:5555 (candidate)",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="依据应用宝官方 FAQ 与公开注册表规范实现路径发现与合成测试，尚未实机验证。",
        references=(
            "https://sj.qq.com/faq/3878",
            "https://sj.qq.com/download",
        ),
        limitations=(
            "5.10.27.10+ 默认关闭 ADB，需用户在应用宝『设置 -> 连续点击性能 7 次 -> 勾选开启开发者模式』手动开启，并启动任意应用激活引擎。",
            "不支持多实例端口解析，默认不开放标准 Root/tcpdump 抓包环境。",
        ),
    ),
)


def _normalize_gameloop_root(candidate: Path) -> Path | None:
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if any((curr / "ui" / n).is_file() for n in ("AndroidEmulator.exe", "AndroidEmulatorEx.exe", "aow_exe.exe")):
            return curr
        if curr.name.lower() == "ui" and any(
            (curr / n).is_file() for n in ("AndroidEmulator.exe", "AndroidEmulatorEx.exe", "aow_exe.exe")
        ):
            return curr.parent
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def _normalize_androws_root(candidate: Path) -> Path | None:
    curr = candidate.parent if candidate.is_file() else candidate
    for _ in range(4):
        if (curr / "Androws.exe").is_file():
            return curr
        app_dir = curr / "Application"
        if app_dir.is_dir():
            try:
                for sub in app_dir.iterdir():
                    if sub.is_dir() and ((sub / "adb.exe").is_file() or (sub / "Androws.exe").is_file()):
                        return curr
            except OSError:
                pass
        if curr.parent == curr:
            break
        curr = curr.parent
    return None


def discover_tencent_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    installs: list[EmulatorInstall] = []
    installs.extend(_discover_gameloop(ctx))
    installs.extend(_discover_androws(ctx))
    return installs


def _discover_gameloop(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str]] = []
    if ctx.explicit_emulator_path and ctx.explicit_emulator_type in {"auto", "", "gameloop", "txgameassistant", "syzs"}:
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ""))

    for subkey in (r"SOFTWARE\Tencent\MobileGamePC\UI", r"SOFTWARE\Tencent\MobileGamePC\AppMarket"):
        ver_hits = ctx.registry.query_across_views(subkey, "Version")
        ver = str(ver_hits[0][1]).strip() if ver_hits else ""
        for src, val in ctx.registry.query_across_views(subkey, "InstallPath"):
            if isinstance(val, str) and val.strip():
                candidates.append((Path(normalize_path_str(val)), src, ver))

    for src, info in query_uninstall_entries(ctx.registry, ("TxGameAssistant", "MobileGamePC")):
        ver = info.get("DisplayVersion") or ""
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, ver))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, ver))

    for drive in ctx.drives():
        for rel in ("Program Files/TxGameAssistant", "Program Files (x86)/TxGameAssistant", "TxGameAssistant"):
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", ""))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() in {"androidemulator.exe", "androidemulatorex.exe", "aow_exe.exe"}:
            candidates.append((proc_exe, f"process:{proc_exe.name}", ""))

    grouped: dict[str, tuple[Path, list[str], str]] = {}
    for path, src, ver in candidates:
        root = _normalize_gameloop_root(path)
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

    spec = TENCENT_SPECS[0]
    out: list[EmulatorInstall] = []
    for root, srcs, ver in grouped.values():
        ui_dir = root / "ui"
        main_exe = next(
            (str(ui_dir / n) for n in ("AndroidEmulator.exe", "AndroidEmulatorEx.exe", "aow_exe.exe") if (ui_dir / n).is_file()),
            "",
        )
        mgr_exe = str(root / "AppMarket" / "AppMarket.exe") if (root / "AppMarket" / "AppMarket.exe").is_file() else ""
        adbs = [str(p) for p in (ui_dir / "adb.exe", root / "adb.exe") if p.is_file()]
        out.append(
            EmulatorInstall(
                emulator_type="gameloop",
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(root),
                data_dir="",
                main_executable=main_exe,
                manager_executable=mgr_exe,
                adb_candidates=[str(p) for p in dedupe_paths(adbs)],
                installed=True,
                running=ctx.is_dir_running(root),
                discovery_sources=srcs,
                confidence="medium",
                limitations=list(spec.limitations),
            )
        )
    return out


def _discover_androws(ctx: ProbeContext) -> list[EmulatorInstall]:
    candidates: list[tuple[Path, str, str]] = []
    if ctx.explicit_emulator_path and ctx.explicit_emulator_type in {"auto", "", "tencent-myapp", "androws", "myapp", "pcyyb"}:
        cleaned = normalize_path_str(ctx.explicit_emulator_path)
        if cleaned:
            candidates.append((Path(cleaned), "config:emulator_path", ""))

    ver_hits = ctx.registry.query_across_views(r"SOFTWARE\Tencent\Androws\Androws", "Version")
    reg_ver = str(ver_hits[0][1]).strip() if ver_hits else ""
    for src, val in ctx.registry.query_across_views(r"SOFTWARE\Tencent\Androws", "InstallPath"):
        if isinstance(val, str) and val.strip():
            candidates.append((Path(normalize_path_str(val)), src, reg_ver))

    for src, info in query_uninstall_entries(ctx.registry, ("Androws", "QMPCMgr_MyApp", "MyApp")):
        ver = info.get("DisplayVersion") or reg_ver
        if info.get("InstallLocation"):
            candidates.append((Path(normalize_path_str(info["InstallLocation"])), src, ver))
        for k in ("DisplayIcon", "UninstallString"):
            if info.get(k):
                exe = parse_executable_from_command(info[k])
                if exe:
                    candidates.append((Path(exe), src, ver))

    for drive in ctx.drives():
        for rel in ("Program Files/Tencent/Androws", "Program Files (x86)/Tencent/Androws", "Tencent/Androws"):
            d = drive / rel
            if d.is_dir():
                candidates.append((d, f"known_dir:{d}", reg_ver))

    for proc_exe in ctx.running_paths():
        if proc_exe.name.lower() == "androws.exe":
            candidates.append((proc_exe, f"process:{proc_exe.name}", reg_ver))

    grouped: dict[str, tuple[Path, list[str], str]] = {}
    for path, src, ver in candidates:
        root = _normalize_androws_root(path)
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

    spec = TENCENT_SPECS[1]
    out: list[EmulatorInstall] = []
    for root, srcs, ver in grouped.values():
        adbs: list[Path] = []
        main_exe = str(root / "Androws.exe") if (root / "Androws.exe").is_file() else ""
        app_dir = root / "Application"
        if ver and (app_dir / ver / "adb.exe").is_file():
            adbs.append(app_dir / ver / "adb.exe")
        if app_dir.is_dir():
            try:
                for sub in sorted(app_dir.iterdir(), reverse=True):
                    if sub.is_dir():
                        if (sub / "adb.exe").is_file():
                            adbs.append(sub / "adb.exe")
                        if not main_exe and (sub / "Androws.exe").is_file():
                            main_exe = str(sub / "Androws.exe")
                        if not ver:
                            ver = sub.name
            except OSError:
                pass
        if (root / "adb.exe").is_file():
            adbs.append(root / "adb.exe")
        out.append(
            EmulatorInstall(
                emulator_type="tencent-myapp",
                brand=spec.brand,
                title=spec.title,
                version=ver,
                install_dir=str(root),
                data_dir="",
                main_executable=main_exe,
                manager_executable="",
                adb_candidates=[str(p) for p in dedupe_paths(adbs)],
                installed=True,
                running=ctx.is_dir_running(root),
                discovery_sources=srcs,
                confidence="medium",
                limitations=list(spec.limitations),
            )
        )
    return out


def discover_tencent_instances(install: EmulatorInstall, ctx: ProbeContext) -> list[EmulatorInstance]:
    if install.emulator_type == "gameloop":
        return [
            EmulatorInstance(
                emulator_type="gameloop",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name="aow-default",
                display_name="腾讯手游助手 (AOW 傲引擎候选)",
                instance_id="aow",
                adb_serial="127.0.0.1:5555",
                adb_port=5555,
                port_status="candidate",
                adb_candidates=list(install.adb_candidates),
                config_path="",
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, "documented_candidate:5555(AOW)"],
                confidence="low",
                limitations=list(install.limitations),
            ),
            EmulatorInstance(
                emulator_type="gameloop",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name="vdi-standard",
                display_name="腾讯手游助手 (VDI 标准引擎候选)",
                instance_id="vdi",
                adb_serial="127.0.0.1:5655",
                adb_port=5655,
                port_status="candidate",
                adb_candidates=list(install.adb_candidates),
                config_path="",
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, "documented_candidate:5655(VDI)"],
                confidence="low",
                limitations=list(install.limitations),
            ),
        ]
    if install.emulator_type == "tencent-myapp":
        return [
            EmulatorInstance(
                emulator_type="tencent-myapp",
                brand=install.brand,
                title=install.title,
                emulator_version=install.version,
                install_dir=install.install_dir,
                instance_name="androws-default",
                display_name="腾讯应用宝电脑版 (Androws 引擎候选)",
                instance_id="androws",
                adb_serial="127.0.0.1:5555",
                adb_port=5555,
                port_status="candidate",
                adb_candidates=list(install.adb_candidates),
                config_path="",
                installed=True,
                running=install.running,
                evidence=[*install.discovery_sources, "documented_candidate:5555(Androws>=5.10.56)"],
                confidence="low",
                limitations=list(install.limitations),
            )
        ]
    return []
