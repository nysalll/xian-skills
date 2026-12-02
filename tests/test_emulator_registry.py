"""Unit tests for the multi-emulator registry, honesty flags, aliases, and serial helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xian_skills.device.emulators import (
    ALAS_REFERENCE_METADATA,
    ALIAS_TO_EMULATOR_ID,
    EMULATOR_REGISTRY,
    EMULATOR_SPECS,
    all_emulator_ids,
    classify_serial_kind,
    console_loopback_pair,
    extract_loopback_port,
    get_emulator_spec,
    is_local_loopback_serial,
    normalize_adb_serial,
    resolve_emulator_filter,
)
from xian_skills.device.emulators.models import VALID_SUPPORT_LEVELS
from xian_skills.errors import XianError

EXPECTED_IDS = {
    "mumu12",
    "mumux",
    "mumu6",
    "ldplayer9",
    "ldplayer14",
    "ldplayer4",
    "ldplayer3",
    "nox",
    "nox64",
    "bluestacks5",
    "bluestacks4",
    "bluestacks4-hyperv",
    "memu",
    "gameloop",
    "tencent-myapp",
    "avd",
    "usb-device",
    "generic-adb",
}


class EmulatorRegistryTests(unittest.TestCase):
    def test_all_required_emulator_ids_present_and_unique(self):
        ids = all_emulator_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), EXPECTED_IDS)
        self.assertEqual(set(EMULATOR_REGISTRY.keys()), EXPECTED_IDS)

    def test_spec_metadata_completeness_and_support_levels(self):
        for spec in EMULATOR_SPECS:
            self.assertTrue(spec.id)
            self.assertTrue(spec.brand)
            self.assertTrue(spec.series)
            self.assertTrue(spec.title)
            self.assertIn(spec.support_level, VALID_SUPPORT_LEVELS)
            self.assertTrue(spec.verification_note)
            as_dict = spec.to_dict()
            self.assertEqual(as_dict["id"], spec.id)
            self.assertIn("limitations", as_dict)

    def test_real_device_verification_honesty(self):
        """Only mumu12 was previously verified on a real emulator; newly added adapters must be marked False."""
        for spec in EMULATOR_SPECS:
            if spec.id == "mumu12":
                self.assertTrue(spec.real_device_verified)
            else:
                self.assertFalse(
                    spec.real_device_verified,
                    f"{spec.id} must not claim real_device_verified=True without real hardware testing",
                )
                self.assertTrue(
                    "尚未" in spec.verification_note or "合成测试" in spec.verification_note,
                    f"Unexpected verification_note for {spec.id}: {spec.verification_note}",
                )

    def test_aliases_and_family_filter_resolution(self):
        self.assertEqual(get_emulator_spec("MuMu").id, "mumu12")
        self.assertEqual(get_emulator_spec("ldplayer").id, "ldplayer9")
        self.assertEqual(get_emulator_spec("yeshen").id, "nox")
        self.assertEqual(get_emulator_spec("bluestacks").id, "bluestacks5")
        self.assertEqual(get_emulator_spec("xiaoyao").id, "memu")
        self.assertEqual(get_emulator_spec("txgameassistant").id, "gameloop")
        self.assertEqual(get_emulator_spec("androws").id, "tencent-myapp")
        self.assertEqual(get_emulator_spec("usb").id, "usb-device")
        self.assertGreater(len(ALIAS_TO_EMULATOR_ID), len(EMULATOR_SPECS))

        self.assertIsNone(resolve_emulator_filter("auto"))
        self.assertIsNone(resolve_emulator_filter(""))
        self.assertEqual(
            resolve_emulator_filter("ldplayer"),
            {"ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"},
        )
        self.assertEqual(resolve_emulator_filter("tencent"), {"gameloop", "tencent-myapp"})
        self.assertEqual(resolve_emulator_filter("mumu12,nox64"), {"mumu12", "nox64"})

        with self.assertRaises(XianError):
            get_emulator_spec("nonexistent-emulator")
        with self.assertRaises(XianError):
            resolve_emulator_filter("unknown-brand")

    def test_alas_reference_metadata_and_mit_compliance_note(self):
        self.assertEqual(ALAS_REFERENCE_METADATA["project"], "AzurLaneAutoScript (ALAS)")
        self.assertIn("LmeSzinc/AzurLaneAutoScript", ALAS_REFERENCE_METADATA["repository"])
        self.assertEqual(len(ALAS_REFERENCE_METADATA["reference_commit"]), 40)
        self.assertIn("MIT", ALAS_REFERENCE_METADATA["license_note"])

    def test_serial_normalization_and_loopback_guards(self):
        # Full-width colon, double-dot typo, slash separator, localhost, bare port
        self.assertEqual(normalize_adb_serial("127.0.0.1：16384"), "127.0.0.1:16384")
        self.assertEqual(normalize_adb_serial("127.0.0..1:5555"), "127.0.0.1:5555")
        self.assertEqual(normalize_adb_serial("127.0.0.1/7555"), "127.0.0.1:7555")
        self.assertEqual(normalize_adb_serial("localhost:62001"), "127.0.0.1:62001")
        self.assertEqual(normalize_adb_serial("21503"), "127.0.0.1:21503")
        self.assertEqual(normalize_adb_serial("emulator_5554"), "emulator-5554")
        # Physical USB serial stays untouched
        self.assertEqual(normalize_adb_serial("R58M42ABCDE"), "R58M42ABCDE")

        self.assertTrue(is_local_loopback_serial("127.0.0.1:7555"))
        self.assertTrue(is_local_loopback_serial("localhost:5555"))
        self.assertFalse(is_local_loopback_serial("192.168.1.20:5555"))
        self.assertFalse(is_local_loopback_serial("emulator-5554"))
        self.assertFalse(is_local_loopback_serial("R58M42ABCDE"))
        self.assertEqual(extract_loopback_port("127.0.0.1:16416"), 16416)
        self.assertIsNone(extract_loopback_port("192.168.1.20:5555"))

        self.assertEqual(classify_serial_kind("127.0.0.1:7555"), "loopback")
        self.assertEqual(classify_serial_kind("emulator-5554"), "emulator-console")
        self.assertEqual(classify_serial_kind("10.0.0.8:5555"), "remote-network")
        self.assertEqual(classify_serial_kind("R58M42ABCDE"), "usb")

    def test_console_loopback_exact_odd_even_pair(self):
        self.assertEqual(console_loopback_pair("emulator-5554"), ("127.0.0.1:5555", "emulator-5554"))
        self.assertEqual(console_loopback_pair("127.0.0.1:5555"), ("127.0.0.1:5555", "emulator-5554"))
        self.assertEqual(console_loopback_pair("127.0.0.1:5559"), ("127.0.0.1:5559", "emulator-5558"))
        # Odd console port or non-standard high MuMu port must NOT synthesize a bogus console pair
        self.assertEqual(console_loopback_pair("emulator-5555"), (None, None))
        self.assertEqual(console_loopback_pair("127.0.0.1:16384"), (None, None))


if __name__ == "__main__":
    unittest.main()
