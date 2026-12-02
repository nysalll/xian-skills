"""Generic standard ADB compatibility (Android Studio AVD, USB physical devices, custom ADB targets)."""

from __future__ import annotations

import os
from pathlib import Path

from xian_skills.config.model import normalize_path_str
from xian_skills.device.emulators.models import EmulatorInstall, EmulatorSpec
from xian_skills.device.emulators.winreg_probe import ProbeContext, dedupe_paths

GENERIC_SPECS: tuple[EmulatorSpec, ...] = (
    EmulatorSpec(
        id="avd",
        brand="Google / Android SDK",
        series="Android Studio Emulator (AVD)",
        title="Android Studio 官方模拟器 (AVD)",
        aliases=("android-avd", "android-emulator", "sdk-emulator"),
        support_level="generic-adb",
        install_discovery=(
            "环境变量 ANDROID_HOME / ANDROID_SDK_ROOT",
            "常见目录 %LOCALAPPDATA%\\Android\\Sdk",
        ),
        main_executables=("emulator/emulator.exe", "emulator/qemu/windows-x86_64/qemu-system-x86_64.exe"),
        manager_executables=("cmdline-tools/latest/bin/avdmanager.bat",),
        adb_executables=("platform-tools/adb.exe",),
        instance_discovery="AVD 启动后自动向 ADB Server 注册 emulator-5554 等标准序列号",
        config_parser="通过标准 ADB Server 在线列表识别，无需额外调用 adb connect",
        port_discovery="标准控制台序列号 emulator-5554 / emulator-5556 等（在线即 confirmed）",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已通过合成测试验证标准 ADB 兼容流程，尚未在真实 AVD 上测试游戏运行。",
        references=("https://developer.android.com/studio/run/emulator-commandline",),
        limitations=(
            "AVD 主要面向应用调试，部分包含商业加固或特定图形要求的移动游戏在 AVD 上可能无法正常启动。",
            "Google Play 镜像默认不开放 adb root，抓包功能需 Google APIs (non-Play) 镜像及内置 tcpdump。",
        ),
    ),
    EmulatorSpec(
        id="usb-device",
        brand="Generic Android",
        series="USB Physical Device",
        title="USB 已授权连接的 Android 实体设备",
        aliases=("usb", "android-phone", "physical-device"),
        support_level="generic-adb",
        install_discovery=("通过标准 adb devices -l 识别非回环硬件序列号",),
        main_executables=(),
        manager_executables=(),
        adb_executables=(),
        instance_discovery="以用户已在设备上点击允许 USB 调试授权的连接为准",
        config_parser="无宿主机模拟器配置文件，按实际设备能力动态判定",
        port_discovery="使用 USB 硬件序列号直连，不走本机回环 TCP 端口",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="已通过合成测试验证标准 ADB 协议连接与包名识别，尚未在真实 USB 实体设备上实测验证；实际提取能力取决于 Android 系统版本与存储权限。",
        references=("https://developer.android.com/tools/adb",),
        limitations=(
            "Android 11+ 未 Root 实体设备受分区存储 (Scoped Storage) 限制，普通 shell 通常无法直接读取 /sdcard/Android/data/<package>/files 下的热更资源。",
            "未 Root 实体机无法执行 adb root 与 tcpdump 本机抓包，但已有本地快照与离线配置查询不受影响。",
        ),
    ),
    EmulatorSpec(
        id="generic-adb",
        brand="Generic ADB",
        series="Standard ADB Compatible Device",
        title="通用标准 ADB 设备（未知品牌模拟器或手动指定端点）",
        aliases=("generic", "custom-adb", "other"),
        support_level="generic-adb",
        install_discovery=("用户显式传入 --device 或已在当前 ADB Server 建立授权连接",),
        main_executables=(),
        manager_executables=(),
        adb_executables=(),
        instance_discovery="不依赖品牌识别，任何已授权标准 ADB 设备均可正常执行能力范围内的命令",
        config_parser="通用 ADB 接口",
        port_discovery="以用户显式配置或 adb devices 实际在线序列号为准",
        synthetic_tested=True,
        real_device_verified=False,
        verification_note="兜底通用 ADB 兼容层，通过合成测试验证。",
        references=("https://developer.android.com/tools/adb",),
        limitations=(
            "无法自动归属模拟器品牌或读取模拟器离线配置文件；各项研究功能按设备实际文件可读性与 Root 权限独立判断。",
        ),
    ),
)


def discover_sdk_avd_installs(ctx: ProbeContext) -> list[EmulatorInstall]:
    sdk_roots: list[tuple[Path, str]] = []
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = (ctx.env.get(var) or "").strip()
        if val:
            cleaned = normalize_path_str(val)
            if cleaned:
                sdk_roots.append((Path(cleaned), f"env:{var}"))
    local = ctx.localappdata_dir()
    if local:
        cand = local / "Android" / "Sdk"
        if cand.is_dir():
            sdk_roots.append((cand, f"known_dir:{cand}"))

    grouped: dict[str, tuple[Path, list[str]]] = {}
    for root, src in sdk_roots:
        emu_exe = root / "emulator" / "emulator.exe"
        adb_exe = root / "platform-tools" / "adb.exe"
        if not emu_exe.is_file() and not adb_exe.is_file():
            continue
        try:
            norm = os.path.normcase(str(root.resolve()))
        except OSError:
            norm = os.path.normcase(str(root))
        if norm not in grouped:
            grouped[norm] = (root, [src])
        elif src not in grouped[norm][1]:
            grouped[norm][1].append(src)

    spec = GENERIC_SPECS[0]
    installs: list[EmulatorInstall] = []
    for root, srcs in grouped.values():
        emu_exe = root / "emulator" / "emulator.exe"
        adb_exe = root / "platform-tools" / "adb.exe"
        # Only report AVD emulator install if emulator binary is actually installed (not standalone platform-tools)
        if not emu_exe.is_file():
            continue
        adbs = [str(adb_exe)] if adb_exe.is_file() else []
        installs.append(
            EmulatorInstall(
                emulator_type="avd",
                brand=spec.brand,
                title=spec.title,
                version="",
                install_dir=str(root),
                data_dir="",
                main_executable=str(emu_exe),
                manager_executable="",
                adb_candidates=[str(p) for p in dedupe_paths(adbs)],
                installed=True,
                running=ctx.is_dir_running(root / "emulator"),
                discovery_sources=srcs,
                confidence="high",
                limitations=list(spec.limitations),
            )
        )
    return installs
