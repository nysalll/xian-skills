"""Unit tests for multi-instance configuration parsing, dynamic ports, encodings, and corruption resilience."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xian_skills.device.emulators import (
    DictRegistryReader,
    EmulatorInstall,
    ProbeContext,
    discover_instances_for_install,
)
from xian_skills.device.emulators.parsers import (
    parse_bluestacks_conf,
    parse_ldplayer_config,
    parse_vbox_adb_ports,
)


def _isolated_ctx(reg: DictRegistryReader | None = None) -> ProbeContext:
    return ProbeContext(registry=reg or DictRegistryReader(), env={}, drive_roots=())


class EmulatorInstancesTests(unittest.TestCase):
    def test_mumu12_multi_instance_nat_nemu_and_bridged_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MuMuPlayer-12.0"
            vms = root / "vms"

            # Instance 0: nested vm_config.json + UTF-8 BOM extra_config.json
            inst0 = vms / "MuMuPlayer-12.0-0" / "configs"
            inst0.mkdir(parents=True)
            (inst0 / "vm_config.json").write_text(
                json.dumps({"vm": {"nat": {"port_forward": {"adb": {"host_port": "16384"}}}}}),
                encoding="utf-8",
            )
            (inst0 / "extra_config.json").write_bytes(
                "\ufeff".encode("utf-8") + json.dumps({"playerName": "修仙主号"}, ensure_ascii=False).encode("utf-8")
            )

            # Instance 1: VirtualBox/Nemu XML forwarding
            inst1 = vms / "MuMuPlayer-12.0-1"
            inst1.mkdir(parents=True)
            (inst1 / "MuMuPlayer-12.0-1.nemu").write_text(
                '<?xml version="1.0"?>\n'
                '<Machine><Network><Adapter slot="0"><NAT>'
                '<Forwarding name="adb" proto="1" hostip="127.0.0.1" hostport="16416" guestport="5555"/>'
                "</NAT></Adapter></Network></Machine>",
                encoding="utf-8",
            )

            # Instance 2: Network bridged mode enabled + malformed extra_config.json
            inst2 = vms / "MuMuPlayer-12.0-2" / "configs"
            inst2.mkdir(parents=True)
            (inst2 / "customer_config.json").write_text(
                json.dumps({"customer": {"network_bridged": "true"}}),
                encoding="utf-8",
            )
            (inst2 / "extra_config.json").write_text("{corrupted json", encoding="utf-8")

            install = EmulatorInstall(
                emulator_type="mumu12",
                brand="NetEase MuMu",
                title="MuMu 12",
                install_dir=str(root),
                data_dir=str(vms),
            )
            instances = discover_instances_for_install(install, _isolated_ctx())
            self.assertEqual(len(instances), 3)

            by_id = {i.instance_id: i for i in instances}
            self.assertEqual(by_id[0].adb_serial, "127.0.0.1:16384")
            self.assertEqual(by_id[0].port_status, "confirmed")
            self.assertEqual(by_id[0].display_name, "修仙主号")

            self.assertEqual(by_id[1].adb_serial, "127.0.0.1:16416")
            self.assertEqual(by_id[1].port_status, "confirmed")

            # Instance 2 has no explicit NAT forward -> candidate formula + bridge mode warning!
            self.assertEqual(by_id[2].port_status, "candidate")
            self.assertTrue(any("桥接" in lim for lim in by_id[2].limitations))
            self.assertTrue(any("JSON 解析失败" in lim for lim in by_id[2].limitations))

    def test_ldplayer_multi_instance_utf16_and_adb_debug_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "LDPlayer9"
            vms = root / "vms"
            cfg_dir = vms / "config"
            cfg_dir.mkdir(parents=True)
            (vms / "leidian0").mkdir(parents=True)
            (vms / "leidian2").mkdir(parents=True)
            (vms / "leidian5").mkdir(parents=True)

            # leidian0.config encoded in UTF-16 LE with adbDebug=1
            (cfg_dir / "leidian0.config").write_bytes(
                json.dumps(
                    {
                        "statusSettings.playerName": "雷电正式服",
                        "basicSettings.adbDebug": 1,
                    },
                    ensure_ascii=False,
                ).encode("utf-16")
            )
            # leidian2.config with adbDebug=0 (disabled)
            (cfg_dir / "leidian2.config").write_text(
                json.dumps(
                    {
                        "statusSettings.playerName": "雷电证道服",
                        "basicSettings.adbDebug": 0,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # leidian5.config corrupted -> must not crash
            (cfg_dir / "leidian5.config").write_text("<<<broken>>>", encoding="utf-8")

            install = EmulatorInstall(
                emulator_type="ldplayer9",
                brand="LDPlayer",
                title="LDPlayer 9",
                install_dir=str(root),
                data_dir=str(vms),
            )
            instances = discover_instances_for_install(install, _isolated_ctx())
            by_idx = {i.instance_id: i for i in instances}

            self.assertEqual(by_idx[0].adb_serial, "127.0.0.1:5555")
            self.assertEqual(by_idx[0].paired_serial, "")
            self.assertEqual(by_idx[0].port_status, "candidate")
            self.assertEqual(by_idx[0].confidence, "medium")
            self.assertEqual(by_idx[0].display_name, "雷电正式服")

            self.assertEqual(by_idx[2].adb_serial, "127.0.0.1:5559")
            self.assertEqual(by_idx[2].paired_serial, "")
            self.assertEqual(by_idx[2].confidence, "low")
            self.assertTrue(any("adbDebug=0" in lim for lim in by_idx[2].limitations))

            self.assertEqual(by_idx[5].adb_serial, "127.0.0.1:5565")

            (vms / "leidian40000").mkdir(parents=True)
            overflow = discover_instances_for_install(install, _isolated_ctx())
            huge = next(item for item in overflow if item.instance_id == 40000)
            self.assertEqual(huge.adb_serial, "")
            self.assertEqual(huge.port_status, "unknown")

    def test_nox_and_memu_vbox_dynamic_ports_and_malformed_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # Nox with non-formula dynamic port 62029 and corrupted XML sibling
            nox_bin = base / "Nox" / "bin"
            nox_vms = nox_bin / "BignoxVMS"
            (nox_vms / "nox").mkdir(parents=True)
            (nox_vms / "Nox_2").mkdir(parents=True)
            (nox_vms / "Nox_broken").mkdir(parents=True)
            (nox_vms / "Nox_remote").mkdir(parents=True)

            (nox_vms / "nox" / "nox.vbox").write_text(
                '<Machine><Forwarding name="port2" hostport="62001" guestport="5555"/></Machine>',
                encoding="utf-8",
            )
            (nox_vms / "Nox_2" / "Nox_2.vbox").write_text(
                '<Machine><Forwarding name="adb" hostport="62029" guestport="5555"/></Machine>',
                encoding="utf-8",
            )
            (nox_vms / "Nox_broken" / "Nox_broken.vbox").write_text(
                "<Machine><UnclosedTag hostport='abc'",
                encoding="utf-8",
            )
            (nox_vms / "Nox_remote" / "Nox_remote.vbox").write_text(
                '<Machine><Forwarding name="adb" hostip="192.168.1.20" hostport="62025" guestport="5555"/></Machine>',
                encoding="utf-8",
            )

            nox_install = EmulatorInstall(
                emulator_type="nox64",
                brand="NoxPlayer",
                title="Nox 64",
                install_dir=str(nox_bin),
                data_dir=str(nox_vms),
            )
            nox_instances = discover_instances_for_install(nox_install, _isolated_ctx())
            by_name = {i.instance_name: i for i in nox_instances}
            self.assertEqual(by_name["nox"].adb_serial, "127.0.0.1:62001")
            self.assertEqual(by_name["nox"].port_status, "confirmed")
            # Dynamic port 62029 read from .vbox instead of static formula 62026!
            self.assertEqual(by_name["Nox_2"].adb_serial, "127.0.0.1:62029")
            self.assertEqual(by_name["Nox_2"].port_status, "confirmed")
            # Corrupted XML falls back gracefully without crashing
            self.assertIn("Nox_broken", by_name)
            self.assertEqual(by_name["Nox_broken"].port_status, "unknown")
            self.assertEqual(by_name["Nox_remote"].adb_serial, "")
            self.assertEqual(by_name["Nox_remote"].port_status, "unknown")
            self.assertTrue(any("非本机" in lim for lim in by_name["Nox_remote"].limitations))

            # MEmu .memu XML
            memu_root = base / "MEmu"
            memu_vms = memu_root / "MemuHyperv VMs"
            (memu_vms / "MEmu_1").mkdir(parents=True)
            (memu_vms / "MEmu_1" / "MEmu_1.memu").write_text(
                '<Machine><Forwarding name="ADB" hostport="21513" guestport="5555"/></Machine>',
                encoding="utf-8",
            )
            memu_install = EmulatorInstall(
                emulator_type="memu",
                brand="MEmu",
                title="MEmu",
                install_dir=str(memu_root),
                data_dir=str(memu_vms),
            )
            memu_instances = discover_instances_for_install(memu_install, _isolated_ctx())
            self.assertEqual(len(memu_instances), 1)
            self.assertEqual(memu_instances[0].adb_serial, "127.0.0.1:21513")
            self.assertEqual(memu_instances[0].port_status, "confirmed")

            # Invalid ports (0, 70000) rejected by parser
            bad_vbox = base / "bad.vbox"
            bad_vbox.write_text(
                '<Machine>'
                '<Forwarding hostport="0" guestport="5555"/>'
                '<Forwarding hostport="70000" guestport="5555"/>'
                "</Machine>",
                encoding="utf-8",
            )
            self.assertEqual(parse_vbox_adb_ports(bad_vbox)["ports"], [])

    def test_bluestacks5_conf_and_bluestacks4_hyperv_registry_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            conf_file = base / "bluestacks.conf"
            conf_text = (
                'bst.enable_adb_access="1"\n'
                'bst.instance.Pie64.display_name="蓝叠正式服"\n'
                'bst.instance.Pie64.status.adb_port="5555"\n'
                'bst.instance.Pie64_1.display_name="蓝叠双开动态端口"\n'
                'bst.instance.Pie64_1.status.adb_port="53210"\n'
                'bst.instance.Nougat64.enable_adb="0"\n'
                'bst.instance.Nougat64.adb_port="5575"\n'
                'bst.instance.BadPort.status.adb_port="99999"\n'
                "malformed_line_without_equals\n"
            )
            conf_file.write_bytes(conf_text.encode("gb18030"))

            parsed = parse_bluestacks_conf(conf_file)
            inst_map = parsed["instances"]
            self.assertTrue(parsed["global_adb_enabled"])
            self.assertEqual(inst_map["Pie64"]["status_adb_port"], 5555)
            self.assertEqual(inst_map["Pie64_1"]["status_adb_port"], 53210)
            self.assertEqual(inst_map["Pie64"]["display_name"], "蓝叠正式服")
            self.assertFalse(inst_map["Nougat64"]["enable_adb"])
            self.assertIsNone(inst_map["BadPort"]["status_adb_port"])

            bs5_install = EmulatorInstall(
                emulator_type="bluestacks5",
                brand="BlueStacks",
                title="BlueStacks 5",
                install_dir=str(base / "client"),
                data_dir=str(base),
            )
            bs5_instances = discover_instances_for_install(bs5_install, _isolated_ctx())
            by_name = {i.instance_name: i for i in bs5_instances}
            self.assertEqual(by_name["Pie64_1"].adb_serial, "127.0.0.1:53210")
            self.assertEqual(by_name["Pie64_1"].port_status, "confirmed")
            self.assertEqual(by_name["Nougat64"].port_status, "candidate")

            # BlueStacks 4 Hyper-V registry port discovery
            reg = DictRegistryReader(
                entries={
                    ("HKLM", "64", r"SOFTWARE\BlueStacks_bgp64_hyperv\Guests\Android\Config"): {
                        "BstAdbPort": 5565,
                    },
                }
            )
            bs4_hv = EmulatorInstall(
                emulator_type="bluestacks4-hyperv",
                brand="BlueStacks",
                title="BlueStacks 4 Hyper-V",
                install_dir=str(base / "bs4hv"),
            )
            hv_instances = discover_instances_for_install(bs4_hv, _isolated_ctx(reg))
            self.assertEqual(len(hv_instances), 1)
            self.assertEqual(hv_instances[0].adb_serial, "127.0.0.1:5565")
            self.assertEqual(hv_instances[0].port_status, "confirmed")

    def test_tencent_gameloop_and_myapp_candidate_ports(self):
        gl_install = EmulatorInstall(
            emulator_type="gameloop",
            brand="Tencent",
            title="GameLoop",
            install_dir="C:\\TxGameAssistant",
        )
        gl_instances = discover_instances_for_install(gl_install, _isolated_ctx())
        self.assertEqual([i.adb_port for i in gl_instances], [5555, 5655])
        self.assertTrue(all(i.port_status == "candidate" for i in gl_instances))

        myapp_install = EmulatorInstall(
            emulator_type="tencent-myapp",
            brand="Tencent",
            title="MyApp",
            install_dir="C:\\Program Files\\Tencent\\Androws",
        )
        myapp_instances = discover_instances_for_install(myapp_install, _isolated_ctx())
        self.assertEqual(len(myapp_instances), 1)
        self.assertEqual(myapp_instances[0].adb_serial, "127.0.0.1:5555")
        self.assertEqual(myapp_instances[0].port_status, "candidate")

    def test_ldplayer_missing_config_returns_safe_defaults(self):
        missing = parse_ldplayer_config(Path("Z:/nonexistent/leidian99.config"))
        self.assertEqual(missing["display_name"], "")
        self.assertIsNone(missing["adb_debug"])


if __name__ == "__main__":
    unittest.main()
