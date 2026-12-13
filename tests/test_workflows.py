"""Regression tests for the entry points used by players and maintainers."""

import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from xian_skills.cli.main import main
from xian_skills.diagnostics.status import load_caps, save_cap
from xian_skills.diagnostics.verify import record_suite, run_suite
from xian_skills.errors import NeedConfirm
from xian_skills.research.plan import init_script


class WorkflowTests(unittest.TestCase):
    def test_device_verification_does_not_report_a_pass_if_selection_is_needed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", XIAN_CONFIG=str(Path(tmp) / "config.json"), XIAN_DATA=tmp, XIAN_HOME=tmp
        ):
            with (
                patch("xian_skills.diagnostics.verify.run_suite", return_value={"ok": True}),
                patch("xian_skills.cli.main._adb", side_effect=NeedConfirm("请选择设备")),
                redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(main(["verify", "--device-check", "--json"]), 4)
            result = json.loads(out.getvalue())
            self.assertFalse(result["ok"])
            self.assertTrue(result["confirm"])
            self.assertNotIn("client_version", load_caps(Path(tmp)))

    def test_skipped_check_is_not_evidence_and_stdout_stays_clean(self):
        class Synthetic(unittest.TestCase):
            def test_frame_and_uplink(self):
                self.skipTest("optional module unavailable")

            def test_demo_matches_persistent_workflow(self):
                print("test output")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(Synthetic)
            with patch("unittest.defaultTestLoader.discover", return_value=suite):
                with redirect_stdout(io.StringIO()) as out:
                    result = run_suite()
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(result["skipped"], 1)
            self.assertEqual(result["checked"], ["player"])
            record_suite(root, result)
            self.assertEqual(load_caps(root)["player"]["state"], "basic_tested")
            self.assertNotIn("uplink", load_caps(root))
            save_cap(root, "player", "verified", "manual")
            record_suite(root, result)
            self.assertEqual(load_caps(root)["player"]["evidence"], "manual")

    def test_reopening_study_preserves_notes_and_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = Path(init_script(root, "古宝")["dir"])
            files = ["study.py", "inputs.json", "RESULT.md"]
            for name in files:
                (dest / name).write_text("user content", encoding="utf-8")
            self.assertCountEqual(init_script(root, "古宝")["preserved"], files)
            for name in files:
                self.assertEqual((dest / name).read_text(encoding="utf-8"), "user content")

    def test_sync_requires_consent_before_accessing_a_device(self):
        for action in ("sync", "pull"):
            with patch("xian_skills.cli.main._adb") as adb, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["client", action, "--channel", "official", "--json"]), 4)
                self.assertTrue(json.loads(out.getvalue())["confirm"])
                adb.assert_not_called()

    def test_local_document_links(self):
        root = Path(__file__).resolve().parents[1]
        for folder in (root, root / "docs", root / "examples"):
            for doc in folder.glob("*.md"):
                for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                    if "://" in target or target.startswith("#"):
                        continue
                    path = doc.parent / target.split("#", 1)[0]
                    self.assertTrue(path.exists(), f"{doc.name}: missing {target}")
