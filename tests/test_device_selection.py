"""Isolated mock tests for ADB selection, multi-device exit code 4, port collisions, and CLI/config compatibility."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xian_skills.cli.main import _adb, main
from xian_skills.client.sync import discover_client
from xian_skills.config.model import load_config
from xian_skills.device.adb import Adb
from xian_skills.device.emulators import (
    DictRegistryReader,
    EmulatorInstance,
    ProbeContext,
    correlate_adb_devices,
    discover_autoconnect_endpoints,
)
from xian_skills.device.select import adb_source, select_adb
from xian_skills.errors import EnvError, NeedConfirm


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"exe")
    return path


class DeviceSelectionAndCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.copy()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ["XIAN_HOME"] = str(self.root / "home")
        os.environ.pop("XIAN_CONFIG", None)
        os.environ["XIAN_DATA"] = str(self.root / "data")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def _empty_ctx(self) -> ProbeContext:
        return ProbeContext(registry=DictRegistryReader(), env={}, drive_roots=())

    def test_adb_source_recognizes_all_brands(self):
        self.assertEqual(adb_source(r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_main\adb.exe"), "mumu")
        self.assertEqual(adb_source(r"D:\LDPlayer\LDPlayer9\adb.exe"), "ldplayer")
        self.assertEqual(adb_source(r"E:\Nox\bin\nox_adb.exe"), "nox")
        self.assertEqual(adb_source(r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe"), "bluestacks")
        self.assertEqual(adb_source(r"D:\Program Files\Microvirt\MEmu\adb.exe"), "memu")
        self.assertEqual(adb_source(r"C:\TxGameAssistant\ui\adb.exe"), "gameloop")
        self.assertEqual(adb_source(r"C:\Program Files\Tencent\Androws\Application\5.10.56\adb.exe"), "tencent-myapp")
        self.assertEqual(adb_source(r"C:\Users\dev\AppData\Local\Android\Sdk\platform-tools\adb.exe"), "android-sdk")

    def test_reuses_running_bluestacks_hd_adb_and_never_switches_on_offline(self):
        hd_adb = _touch(self.root / "BlueStacks_nxt" / "HD-Adb.exe")
        ld_adb = _touch(self.root / "LDPlayer9" / "adb.exe")
        ctx = self._empty_ctx()

        with patch("xian_skills.device.select.running_adb_exes", return_value=[str(hd_adb)]), patch(
            "xian_skills.device.select._candidate_adbs", return_value=[str(ld_adb), str(hd_adb)]
        ), patch.object(
            Adb,
            "devices",
            return_value=[{"serial": "127.0.0.1:5555", "state": "offline", "model": "", "raw": ""}],
        ):
            report = select_adb(str(ld_adb), auto_connect=False, replace=False, ctx=ctx)

        self.assertEqual(Path(report["adb"]), hd_adb)
        self.assertEqual(report["source"], "bluestacks")
        self.assertEqual(report["offline"], ["127.0.0.1:5555"])
        self.assertIn("切勿再切换另一套 adb.exe", report["diagnosis"])

    def test_neutral_sdk_adb_preferred_when_multiple_emulators_installed_and_no_server_running(self):
        mumu_adb = _touch(self.root / "Netease" / "MuMuPlayer-12.0" / "shell" / "adb.exe")
        ld_adb = _touch(self.root / "LDPlayer9" / "adb.exe")
        sdk_adb = _touch(self.root / "Android" / "Sdk" / "platform-tools" / "adb.exe")
        ctx = self._empty_ctx()

        with patch("xian_skills.device.select.running_adb_exes", return_value=[]), patch(
            "xian_skills.device.select._candidate_adbs",
            return_value=[str(mumu_adb), str(ld_adb), str(sdk_adb)],
        ), patch.object(Adb, "devices", return_value=[]):
            report = select_adb("", auto_connect=False, ctx=ctx)

        self.assertEqual(Path(report["adb"]), sdk_adb)
        self.assertEqual(report["source"], "android-sdk")

    def test_autoconnect_never_scans_unconfirmed_formula_ports_or_remote_ips(self):
        instances = [
            EmulatorInstance(
                emulator_type="nox",
                brand="Nox",
                instance_id=0,
                instance_name="nox",
                adb_port=62001,
                adb_serial="127.0.0.1:62001",
                port_status="confirmed",
                confidence="high",
            ),
            EmulatorInstance(
                emulator_type="gameloop",
                brand="Tencent",
                instance_id=0,
                instance_name="gameloop-aow",
                adb_port=5555,
                adb_serial="127.0.0.1:5555",
                port_status="candidate",
                confidence="low",
                running=None,
            ),
            EmulatorInstance(
                emulator_type="ldplayer9",
                brand="LDPlayer",
                instance_id=0,
                instance_name="leidian0",
                adb_port=5557,
                adb_serial="127.0.0.1:5557",
                port_status="candidate",
                confidence="medium",
                running=True,
            ),
        ]
        ctx = self._empty_ctx()
        endpoints = discover_autoconnect_endpoints(ctx, instances=instances)
        serials = [ep["serial"] for ep in endpoints]
        self.assertIn("127.0.0.1:62001", serials)
        self.assertNotIn("127.0.0.1:5557", serials)
        self.assertNotIn("127.0.0.1:5555", serials)

        # Remote network IP in target_device must NOT trigger `adb connect`
        sdk_adb = _touch(self.root / "platform-tools" / "adb.exe")
        with patch("xian_skills.device.select.running_adb_exes", return_value=[]), patch(
            "xian_skills.device.select._candidate_adbs", return_value=[str(sdk_adb)]
        ), patch("xian_skills.device.select.discover_endpoints", return_value=[]), patch.object(
            Adb, "devices", return_value=[]
        ), patch.object(
            Adb, "connect"
        ) as mock_conn:
            rep = select_adb(
                str(sdk_adb),
                auto_connect=True,
                target_device="192.168.1.99:5555",
                ctx=ctx,
            )
            mock_conn.assert_not_called()
            self.assertIn("非本机回环网络地址", rep["diagnosis"])

    def test_multiple_running_adb_clients_do_not_connect(self):
        first = _touch(self.root / "LDPlayer9" / "adb.exe")
        second = _touch(self.root / "BlueStacks_nxt" / "HD-Adb.exe")
        requested = _touch(self.root / "Android" / "Sdk" / "platform-tools" / "adb.exe")
        ctx = self._empty_ctx()
        with patch("xian_skills.device.select.running_adb_exes", return_value=[str(first), str(second)]), patch(
            "xian_skills.device.select._candidate_adbs", return_value=[str(requested), str(second), str(first)]
        ), patch(
            "xian_skills.device.select.discover_endpoints",
            return_value=[{"serial": "127.0.0.1:5555", "source": "confirmed"}],
        ), patch.object(Adb, "devices") as mock_devices, patch.object(Adb, "connect") as mock_conn:
            report = select_adb(
                str(requested),
                auto_connect=True,
                replace=True,
                target_device="127.0.0.1:5655",
                ctx=ctx,
            )
        self.assertEqual(Path(report["adb"]), first)
        mock_devices.assert_not_called()
        mock_conn.assert_not_called()
        self.assertIn("不调用 adb", report["note"])
        self.assertIn("不调用 adb", report["diagnosis"])
        self.assertIn("已忽略切换", report["note"])

    def test_port_collision_ambiguous_vs_running_disambiguation_and_paired_dedupe(self):
        ld_inst = EmulatorInstance(
            emulator_type="ldplayer9",
            brand="LDPlayer",
            instance_id=0,
            instance_name="leidian0",
            display_name="雷电主号",
            install_dir="D:\\LDPlayer9",
            adb_port=5555,
            adb_serial="127.0.0.1:5555",
            paired_serial="emulator-5554",
            port_status="candidate",
            confidence="medium",
            running=None,
        )
        bs_inst = EmulatorInstance(
            emulator_type="bluestacks5",
            brand="BlueStacks",
            instance_id=0,
            instance_name="Pie64",
            display_name="蓝叠主号",
            install_dir="C:\\BlueStacks_nxt",
            adb_port=5555,
            adb_serial="127.0.0.1:5555",
            port_status="confirmed",
            confidence="high",
            running=None,
        )

        # 1. Without running process or explicit filter, shared port 5555 is marked ambiguous (not guessed)
        adb_rows = [{"serial": "127.0.0.1:5555", "state": "device", "model": "SM-S9080"}]
        corr_ambig = correlate_adb_devices(adb_rows, [ld_inst, bs_inst])
        self.assertEqual(corr_ambig["devices"][0]["match_status"], "ambiguous")
        self.assertEqual(len(corr_ambig["devices"][0]["ambiguous_candidates"]), 2)

        # 2. A candidate formula pair must not swallow a separate emulator-5554 device.
        ld_inst.running = True
        bs_inst.running = False
        paired_rows = [
            {"serial": "127.0.0.1:5555", "state": "device", "model": "LD"},
            {"serial": "emulator-5554", "state": "device", "model": "sdk_gphone64"},
        ]
        corr_paired = correlate_adb_devices(paired_rows, [ld_inst, bs_inst])
        self.assertEqual(corr_paired["online"], ["127.0.0.1:5555", "emulator-5554"])
        by_paired = {d["serial"]: d for d in corr_paired["devices"]}
        self.assertEqual(by_paired["127.0.0.1:5555"]["emulator_type"], "ldplayer9")
        self.assertEqual(by_paired["emulator-5554"]["emulator_type"], "avd")
        self.assertEqual(by_paired["emulator-5554"]["match_status"], "generic_console")

        # 2b. An explicitly confirmed pair may collapse, but a nearby console serial stays separate.
        confirmed = EmulatorInstance(
            emulator_type="ldplayer9",
            brand="LDPlayer",
            instance_id=0,
            instance_name="leidian0",
            display_name="雷电主号",
            install_dir="D:\\LDPlayer9",
            adb_port=5555,
            adb_serial="127.0.0.1:5555",
            paired_serial="emulator-5554",
            port_status="confirmed",
            confidence="high",
        )
        confirmed_rows = [
            {"serial": "127.0.0.1:5555", "state": "device", "model": "LD"},
            {"serial": "emulator-5554", "state": "device", "model": "LD"},
            {"serial": "emulator-5556", "state": "device", "model": "sdk_gphone64"},
        ]
        corr_confirmed = correlate_adb_devices(confirmed_rows, [confirmed])
        self.assertEqual(corr_confirmed["online"], ["127.0.0.1:5555", "emulator-5556"])
        self.assertEqual(corr_confirmed["raw_online"], ["127.0.0.1:5555", "emulator-5554", "emulator-5556"])
        by_confirmed = {d["serial"]: d for d in corr_confirmed["devices"]}
        self.assertEqual(by_confirmed["emulator-5556"]["emulator_type"], "avd")

        # 3. Nearby ports (5555 vs 5557) for TWO distinct instances must NEVER be merged!
        ld_inst2 = EmulatorInstance(
            emulator_type="ldplayer9",
            brand="LDPlayer",
            instance_id=1,
            instance_name="leidian1",
            display_name="雷电小号",
            install_dir="D:\\LDPlayer9",
            adb_port=5557,
            adb_serial="127.0.0.1:5557",
            paired_serial="emulator-5556",
            port_status="candidate",
            confidence="medium",
            running=True,
        )
        two_inst_rows = [
            {"serial": "127.0.0.1:5555", "state": "device", "model": "LD0"},
            {"serial": "127.0.0.1:5557", "state": "device", "model": "LD1"},
        ]
        corr_two = correlate_adb_devices(two_inst_rows, [ld_inst, ld_inst2])
        self.assertEqual(len(corr_two["online"]), 2)

        # 4. Generic fallback for USB phone, AVD console, and unknown ADB port
        generic_rows = [
            {"serial": "R58M99999XYZ", "state": "device", "model": "Pixel_8"},
            {"serial": "emulator-5560", "state": "device", "model": "sdk_gphone64"},
            {"serial": "127.0.0.1:59999", "state": "unauthorized", "model": ""},
        ]
        corr_gen = correlate_adb_devices(generic_rows, [])
        by_s = {d["serial"]: d for d in corr_gen["devices"]}
        self.assertEqual(by_s["R58M99999XYZ"]["emulator_type"], "usb-device")
        self.assertEqual(by_s["emulator-5560"]["emulator_type"], "avd")
        self.assertEqual(by_s["127.0.0.1:59999"]["emulator_type"], "generic-adb")
        self.assertEqual(corr_gen["unauthorized"], ["127.0.0.1:59999"])

    def test_cli_multi_device_returns_exit_code_4_without_mumu_bias_and_handles_unauthorized(self):
        cfg = load_config()
        fake_adb = _touch(self.root / "platform-tools" / "adb.exe")

        multi_report = {
            "adb": str(fake_adb),
            "source": "android-sdk",
            "online": ["127.0.0.1:16384", "127.0.0.1:62001"],
            "raw_online": ["127.0.0.1:16384", "127.0.0.1:62001"],
            "online_details": [
                {
                    "serial": "127.0.0.1:16384",
                    "emulator_type": "mumu12",
                    "brand": "NetEase MuMu",
                    "instance_name": "MuMuPlayer-12.0-0",
                    "display_name": "MuMu主号",
                },
                {
                    "serial": "127.0.0.1:62001",
                    "emulator_type": "nox64",
                    "brand": "NoxPlayer",
                    "instance_name": "nox",
                    "display_name": "夜神副号",
                },
            ],
            "offline": [],
            "unauthorized": [],
            "paired_aliases": {},
            "diagnosis": "",
        }

        with patch("xian_skills.device.select.select_adb", return_value=multi_report):
            # Must NOT favor MuMu! Must raise NeedConfirm (exit code 4) listing both brands & instances
            with self.assertRaises(NeedConfirm) as ctx_err:
                _adb(cfg, device="")
            self.assertEqual(ctx_err.exception.code, 4)
            self.assertIn("127.0.0.1:16384", str(ctx_err.exception))
            self.assertIn("127.0.0.1:62001", str(ctx_err.exception))
            self.assertIn("MuMu主号", str(ctx_err.exception))
            self.assertIn("夜神副号", str(ctx_err.exception))

            # CLI exit code check (4)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["client", "discover", "--json"])
            self.assertEqual(code, 4)
            out_payload = json.loads(buf.getvalue())
            self.assertEqual(out_payload["devices"], ["127.0.0.1:16384", "127.0.0.1:62001"])

            # Configuring emulator_type="nox" selects the single matching Nox device cleanly!
            cfg.data["emulator_type"] = "nox"
            selected = _adb(cfg, device="")
            self.assertEqual(selected.serial, "127.0.0.1:62001")

        # Unauthorized device check
        unauth_report = {
            "adb": str(fake_adb),
            "source": "android-sdk",
            "online": [],
            "raw_online": [],
            "online_details": [],
            "offline": [],
            "unauthorized": ["127.0.0.1:5555"],
            "paired_aliases": {},
            "diagnosis": "设备 127.0.0.1:5555 处于 unauthorized（未授权调试）。",
        }
        cfg_clean = load_config()
        with patch("xian_skills.device.select.select_adb", return_value=unauth_report):
            with self.assertRaises(EnvError) as env_err:
                _adb(cfg_clean, device="127.0.0.1:5555")
            self.assertIn("unauthorized", str(env_err.exception))

    def test_backward_compatible_config_cli_commands_and_non_root_client_discovery(self):
        # 1. Old schema v1 config without emulator_type/path/instance loads cleanly
        legacy_cfg_path = self.root / "legacy_config.json"
        legacy_cfg_path.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "data_dir": str(self.root / "data"),
                    "adb_path": "",
                    "device": "",
                    "auto_connect": True,
                }
            ),
            encoding="utf-8",
        )
        loaded = load_config(legacy_cfg_path)
        self.assertEqual(loaded.data["emulator_type"], "auto")
        self.assertEqual(loaded.data["emulator_path"], "")
        self.assertEqual(loaded.data["emulator_instance"], "")
        self.assertEqual(loaded.package("official"), "com.leiting.xian")
        self.assertEqual(loaded.package("zhengdao"), "com.leiting.m71")

        # 2. `xian init` with new emulator options and full-width colon serial normalization
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(
                [
                    "init",
                    "--emulator-type",
                    "ldplayer9",
                    "--emulator-instance",
                    "leidian0",
                    "--device",
                    "127.0.0.1：5555",
                    "--json",
                ]
            )
        self.assertEqual(code, 0)
        saved = load_config()
        self.assertEqual(saved.data["emulator_type"], "ldplayer9")
        self.assertEqual(saved.data["emulator_instance"], "leidian0")
        self.assertEqual(saved.data["device"], "127.0.0.1:5555")

        # 3. `xian emulators --json` & `xian devices --no-connect --json` (isolated, zero subprocesses)
        buf_emu = io.StringIO()
        with patch("xian_skills.device.emulators.registry.discover_emulators", return_value=[]), patch(
            "xian_skills.device.emulators.registry.discover_all_instances", return_value=[]
        ), redirect_stdout(buf_emu):
            self.assertEqual(main(["emulators", "--type", "ldplayer", "--json"]), 0)
        emu_json = json.loads(buf_emu.getvalue())
        self.assertEqual(len(emu_json["supported_specs"]), 4)

        buf_dev = io.StringIO()
        with patch(
            "xian_skills.device.select.select_adb",
            return_value={"adb": None, "source": "", "devices": [], "online": [], "offline": [], "note": "", "diagnosis": ""},
        ), redirect_stdout(buf_dev):
            self.assertEqual(main(["devices", "--no-connect", "--json"]), 0)

        # 4. Non-root emulator (e.g. BlueStacks 5 / GameLoop) client discovery succeeds without root or tcpdump!
        fake_exe = _touch(self.root / "HD-Adb.exe")
        adb = Adb(str(fake_exe), "127.0.0.1:5555")

        def fake_shell(cmd: str, timeout: int = 120):
            if cmd == "id":
                return subprocess.CompletedProcess(["adb"], 0, stdout="uid=2000(shell) gid=2000(shell)\n", stderr="")
            if "tcpdump" in cmd:
                return subprocess.CompletedProcess(["adb"], 1, stdout="", stderr="not found")
            if "com.leiting.xian" in cmd and cmd.startswith("pm path"):
                return subprocess.CompletedProcess(["adb"], 0, stdout="package:/data/app/com.leiting.xian/base.apk\n", stderr="")
            if "com.leiting.m71" in cmd and cmd.startswith("pm path"):
                return subprocess.CompletedProcess(["adb"], 1, stdout="", stderr="")
            if "ls -d '/sdcard/Android/data/com.leiting.xian/files'" in cmd:
                return subprocess.CompletedProcess(["adb"], 0, stdout="/sdcard/Android/data/com.leiting.xian/files\n", stderr="")
            if "cat '/sdcard/Android/data/com.leiting.xian/files/version.txt'" in cmd:
                return subprocess.CompletedProcess(["adb"], 0, stdout="1.0.261101\n1.0.261201\n", stderr="")
            return subprocess.CompletedProcess(["adb"], 1, stdout="", stderr="")

        with patch.object(adb, "shell", side_effect=fake_shell):
            client_info = discover_client(adb, saved.data["channels"])

        layers = client_info["capability_layers"]
        self.assertTrue(layers["adb_connected"])
        self.assertTrue(layers["adb_authorized"])
        self.assertTrue(layers["client_package_present"])
        self.assertTrue(layers["client_version_readable"])
        self.assertTrue(layers["external_data_readable"])
        self.assertFalse(layers["shell_root_now"])
        self.assertFalse(layers["tcpdump_binary_present"])
        official = next(c for c in client_info["clients"] if c["channel"] == "official")
        self.assertEqual(official["version"]["current_version"], "1.0.261201")


if __name__ == "__main__":
    unittest.main()
