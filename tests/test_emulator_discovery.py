"""Isolated synthetic tests for Windows registry & filesystem emulator installation discovery."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xian_skills.device.emulators import (
    DictRegistryReader,
    ProbeContext,
    RegistryReader,
    collect_discovered_adb_binaries,
    discover_emulators,
    parse_executable_from_command,
)


def _touch(path: Path, content: bytes = b"stub") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class BrokenRegistryReader(RegistryReader):
    """Simulates safe degradation when registry keys are inaccessible."""

    def query_value(self, hive: str, subkey: str, value_name: str, view: str = "default"):
        return None

    def list_subkeys(self, hive: str, subkey: str, view: str = "default") -> list[str]:
        return []


class EmulatorDiscoveryTests(unittest.TestCase):
    def test_parse_executable_from_uninstall_and_icon_strings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "中文 空格 目录 (x64)" / "MuMuPlayer-12.0"
            uninst = _touch(root / "uninstall.exe")
            icon = _touch(root / "shell" / "MuMuPlayer.exe")

            self.assertEqual(
                Path(parse_executable_from_command(f'"{uninst}" -u --silent')),
                uninst,
            )
            self.assertEqual(
                Path(parse_executable_from_command(f"{icon},0")),
                icon,
            )
            self.assertEqual(
                Path(parse_executable_from_command(f"{uninst} /U")),
                uninst,
            )

    def test_multi_brand_registry_and_custom_drive_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. MuMu 12 v5.0 (`nx_main\MuMuNxMain.exe` + `nx_main\adb.exe`) in path with spaces & Chinese
            mumu5_dir = base / "自定义盘_D" / "模拟器 (MuMu 5.0)" / "MuMuPlayer-12.0"
            _touch(mumu5_dir / "nx_main" / "MuMuNxMain.exe")
            _touch(mumu5_dir / "nx_main" / "adb.exe")
            (mumu5_dir / "vms").mkdir(parents=True)

            # 2. MuMu 6 legacy
            mumu6_dir = base / "Netease" / "MuMu6"
            _touch(mumu6_dir / "emulator" / "nemu" / "EmulatorShell" / "NemuPlayer.exe")
            _touch(mumu6_dir / "emulator" / "nemu" / "vmonitor" / "bin" / "adb_server.exe")

            # 3. LDPlayer 9 (via XuanZhi HKCU) & LDPlayer 14 (via Uninstall)
            ld9_dir = base / "Games (x64)" / "LDPlayer9"
            ld9_exe = _touch(ld9_dir / "dnplayer.exe")
            _touch(ld9_dir / "adb.exe")

            ld14_dir = base / "Games (x64)" / "LDPlayer14"
            _touch(ld14_dir / "dnplayer.exe")
            _touch(ld14_dir / "adb.exe")

            # 4. Nox 64-bit
            nox64_dir = base / "Program Files" / "Nox64"
            _touch(nox64_dir / "bin" / "Nox.exe")
            _touch(nox64_dir / "bin" / "nox_adb.exe")

            # 5. BlueStacks 5 China with custom UserDefinedDir
            bs5_client = base / "BlueStacks_nxt_cn"
            bs5_data = base / "BlueStacksData_CN"
            _touch(bs5_client / "HD-Player.exe")
            _touch(bs5_client / "HD-Adb.exe")
            (bs5_data / "bluestacks.conf").parent.mkdir(parents=True, exist_ok=True)
            (bs5_data / "bluestacks.conf").write_text('bst.instance.Pie64.status.adb_port="5555"\n', encoding="utf-8")

            # 6. BlueStacks 4 Hyper-V
            bs4_hv = base / "BlueStacks_bgp64_hyperv"
            _touch(bs4_hv / "HD-Player.exe")
            _touch(bs4_hv / "HD-Adb.exe")

            # 7. MEmu (逍遥)
            memu_root = base / "Microvirt"
            memu_dir = memu_root / "MEmu"
            _touch(memu_dir / "MEmu.exe")
            _touch(memu_dir / "adb.exe")

            # 8. Tencent GameLoop (via WOW6432Node 32-bit view) & Tencent MyApp (Androws 5.10.56+)
            gl_root = base / "TxGameAssistant"
            gl_ui = gl_root / "ui"
            _touch(gl_ui / "AndroidEmulatorEx.exe")
            _touch(gl_ui / "adb.exe")

            myapp_dir = base / "Tencent" / "Androws"
            _touch(myapp_dir / "Androws.exe")
            _touch(myapp_dir / "Application" / "5.10.56.10" / "adb.exe")

            # 9. Android SDK AVD
            sdk_dir = base / "Android" / "Sdk"
            _touch(sdk_dir / "emulator" / "emulator.exe")
            _touch(sdk_dir / "platform-tools" / "adb.exe")

            # 10. Stale uninstalled residual path (directory does NOT exist)
            stale_uninst = base / "DeletedEmulator" / "uninstall.exe"

            reg = DictRegistryReader(
                entries={
                    ("HKLM", "64", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer-12.0"): {
                        "DisplayIcon": f'"{mumu5_dir / "nx_main" / "MuMuNxMain.exe"}",0',
                        "DisplayVersion": "5.0.2",
                    },
                    # Duplicate entry in HKCU pointing to same MuMu 12 install to verify deduplication
                    ("HKCU", "*", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer"): {
                        "UninstallString": f'"{mumu5_dir / "nx_main" / "MuMuNxMain.exe"}" -u',
                    },
                    ("HKLM", "32", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Nemu"): {
                        "DisplayIcon": str(mumu6_dir / "emulator" / "nemu" / "EmulatorShell" / "NemuPlayer.exe"),
                    },
                    ("HKCU", "*", r"SOFTWARE\XuanZhi\LDPlayer9"): {
                        "InstallDir": str(ld9_dir),
                    },
                    ("HKLM", "64", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\LDPlayer14"): {
                        "DisplayName": "雷电模拟器 14",
                        "InstallLocation": str(ld14_dir),
                    },
                    ("HKLM", "64", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Nox64"): {
                        "DisplayName": "夜神模拟器64位",
                        "InstallLocation": str(nox64_dir),
                    },
                    ("HKLM", "64", r"SOFTWARE\BlueStacks_nxt_cn"): {
                        "InstallDir": str(bs5_client),
                        "UserDefinedDir": str(bs5_data),
                    },
                    ("HKLM", "64", r"SOFTWARE\BlueStacks_bgp64_hyperv"): {
                        "InstallDir": str(bs4_hv),
                    },
                    ("HKLM", "64", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MEmu"): {
                        "InstallLocation": str(memu_root),
                    },
                    ("HKLM", "32", r"SOFTWARE\WOW6432Node\Tencent\MobileGamePC\UI"): {
                        "InstallPath": str(gl_ui),
                    },
                    ("HKLM", "64", r"SOFTWARE\Tencent\Androws"): {
                        "InstallPath": str(myapp_dir),
                    },
                    ("HKLM", "64", r"SOFTWARE\Tencent\Androws\Androws"): {
                        "Version": "5.10.56.10",
                    },
                    # Stale entry for deleted emulator
                    ("HKLM", "64", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\LDPlayer4"): {
                        "UninstallString": str(stale_uninst),
                    },
                }
            )

            ctx = ProbeContext(
                registry=reg,
                env={"ANDROID_HOME": str(sdk_dir)},
                drive_roots=(),
                running_executables=[str(ld9_exe)],
            )

            installs = discover_emulators(ctx)
            found_types = [inst.emulator_type for inst in installs]

            self.assertEqual(found_types.count("mumu12"), 1)
            self.assertIn("mumu6", found_types)
            self.assertIn("ldplayer9", found_types)
            self.assertIn("ldplayer14", found_types)
            self.assertNotIn("ldplayer4", found_types)  # stale residual filtered out!
            self.assertIn("nox64", found_types)
            self.assertIn("bluestacks5", found_types)
            self.assertIn("bluestacks4-hyperv", found_types)
            self.assertIn("memu", found_types)
            self.assertIn("gameloop", found_types)
            self.assertIn("tencent-myapp", found_types)
            self.assertIn("avd", found_types)

            # Check running process annotation
            ld9_inst = next(i for i in installs if i.emulator_type == "ldplayer9")
            self.assertTrue(ld9_inst.running)
            mumu_inst = next(i for i in installs if i.emulator_type == "mumu12")
            self.assertFalse(mumu_inst.running)

            # Check bundled ADB collection
            adb_rows = collect_discovered_adb_binaries(ctx, installs=installs)
            self.assertGreaterEqual(len(adb_rows), 10)

    def test_registry_failure_degrades_gracefully_to_explicit_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            ld_dir = Path(tmp) / "D_Drive" / "LDPlayer9"
            exe = _touch(ld_dir / "dnplayer.exe")
            _touch(ld_dir / "adb.exe")

            ctx = ProbeContext(
                registry=BrokenRegistryReader(),
                env={},
                drive_roots=(),
                explicit_emulator_path=str(exe),
            )
            installs = discover_emulators(ctx)
            self.assertEqual(len(installs), 1)
            self.assertEqual(installs[0].emulator_type, "ldplayer9")
            self.assertEqual(Path(installs[0].install_dir).resolve(), ld_dir.resolve())


if __name__ == "__main__":
    unittest.main()
