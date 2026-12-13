"""Player workflows use only an isolated, synthetic ledger."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from xian_skills.cli.main import main


class PlayerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            {
                "XIAN_CONFIG": str(self.root / "test.json"),
                "XIAN_HOME": str(self.root / "home"),
                "XIAN_DATA": str(self.root / "测试 账本"),
            },
        )
        env.start()
        self.addCleanup(env.stop)

    def cli(self, command, code=0):
        output = io.StringIO()
        with redirect_stdout(output):
            rc = main(["player", *command.split(), "--json"])
        self.assertEqual(rc, code, output.getvalue())
        return json.loads(output.getvalue())

    def start(self):
        return self.cli("record --item 机缘 --date 2025-01-01 --opening 1000 --income 150 --expense 50")

    def test_demo_and_empty_query_have_no_side_effects(self):
        demo = self.cli("demo")
        self.assertTrue(demo["demo"])
        self.assertEqual([plan["days"] for plan in demo["plans"]], [8, 11])
        self.cli("plan --item 机缘", 1)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rejected_first_entry_does_not_leave_an_empty_database(self):
        self.cli("record --item 机缘 --income 30", 1)
        self.cli("record --item 机缘 --opening 1 --expense 2", 1)
        self.cli("plan --item 机缘", 1)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_demo_matches_persistent_workflow(self):
        self.start()
        self.cli("record --item 机缘 --date 2025-01-02 --income 150 --expense 50")
        self.cli("goal --item 机缘 --target 2000")
        before = self.cli("plan --item 机缘")
        data = self.cli("plan --item 机缘 --spend 300 --spend 1201 --spend 300")
        self.assertEqual(data["plans"][:2], self.cli("demo")["plans"])
        self.assertFalse(data["plans"][2]["affordable"])
        self.assertEqual(before, self.cli("plan --item 机缘"))
        self.assertEqual((data["income"], data["expense"], data["balance"]), (300, 100, 1200))

    def test_duplicate_and_correction_rollback(self):
        self.assertEqual(self.start(), self.start())
        self.cli("record --item 机缘 --date 2025-01-02 --expense 1050")
        change = "record --item 机缘 --date 2025-01-01 --income 20"
        self.cli(change, 1)
        self.cli(change + " --replace", 1)
        self.assertEqual(self.cli("plan --item 机缘")["balance"], 50)
        fixed = self.cli(change + " --opening 1100 --replace")
        self.assertEqual(fixed["balance"], 70)
        self.assertEqual(fixed["recorded_date"], "2025-01-01")

    def test_missing_dates_do_not_imply_zero_income(self):
        self.start()
        goal = self.cli("goal --item 机缘 --target 1111")
        self.assertIsNone(goal["plans"][0]["days"])
        entry = self.cli("record --item 机缘 --date 2025-01-03 --expense 100")
        self.assertEqual(entry["missing_days"], 1)
        self.assertIsNone(entry["daily_net"])
        manual = self.cli("plan --item 机缘 --daily 10")
        self.assertEqual(manual["plans"][0]["days"], 12)
        self.assertEqual(manual["rate_source"], "manual")
        fixed = self.cli("record --item 机缘 --date 2025-01-02")
        self.assertEqual(fixed["missing_days"], 0)
        self.assertEqual(fixed["daily_net"], 0)
        self.assertIsNone(fixed["plans"][0]["days"])
        recent = self.cli("plan --item 机缘 --days 2")
        self.assertEqual((recent["daily_net"], recent["balance"]), (-50, 1000))
        self.assertEqual(self.cli("goal --item 机缘 --target 999")["plans"][0]["days"], 0)

    def test_profiles_and_items_are_independent(self):
        self.start()
        self.cli("record --profile 小号 --item 机缘 --opening 10")
        self.cli("record --item 灵石 --opening 20")
        self.assertEqual(self.cli("plan --profile 小号 --item 机缘")["balance"], 10)
        self.assertEqual(self.cli("plan --item 机缘")["balance"], 1100)
        self.assertEqual(self.cli("plan --item 灵石")["balance"], 20)
        self.cli("goal --item 不存在 --target 99", 1)

    def test_invalid_inputs_leave_prior_balance_alone(self):
        self.start()
        for args in (
            "--date 2025-02-29",
            "--date 9999-01-01",
            "--date 2024-01-01",
            "--opening 9 --date 2025-01-02",
            "--expense -1",
            "--income 10000000000000000",
        ):
            with self.subTest(args=args):
                self.cli("record --item 机缘 " + args, 1)
        self.cli("plan --item 机缘 --days 0", 1)
        self.cli("goal --item 机缘 --target 0", 1)
        self.assertEqual(self.cli("plan --item 机缘")["balance"], 1100)
