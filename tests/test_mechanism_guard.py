"""Synthetic counterexamples for conclusions that cannot follow from a client export."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from xian_skills.cli.main import main
from xian_skills.errors import XianError
from xian_skills.query.ask import ask, build_catalog, load_catalog
from xian_skills.research.run import run_question


class MechanismGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tables = self.root / "tables"
        self.index = self.root / "catalog"
        self.src = self.root / "src"
        self.src.mkdir()
        self.tables.mkdir()
        self.provenance = {"channel": "official", "version": "1", "snapshot": "s1"}
        self.table("reward", {"7": {"name": "云纹箱", "bonus_rate": 8}})
        self.build()

    def table(self, stem, data, **attrs):
        path = self.tables / f"{stem}.lua.json"
        path.write_text(json.dumps({"data": data, **attrs}), encoding="utf-8")

    def build(self):
        build_catalog(self.tables, self.index, self.provenance)

    def lua(self, path, code):
        file = self.src / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(code, encoding="utf-8")

    def inspect(self, *terms, out=None):
        return run_question("云纹箱奖励", self.index, out, terms=list(terms) or ["bonus_rate"])

    def test_configuration_without_consumer_is_not_live_or_retired(self):
        self.lua("Config_Lua/reward.lua", "return cfg.bonus_rate")
        self.lua(
            "example.lua",
            "-- bonus_rate\n--[=[\nreturn cfg.bonus_rate\n]=]\n"
            "local label = 'bonus_rate'\nlocal help = [[bonus_rate]]\n"
            "return cfg.bonus_rate_old + cfg.BONUS_RATE -- cfg.bonus_rate",
        )
        result = self.inspect(out=self.root / "out")
        self.assertEqual(result["evidence"]["scope"], "config_only")
        self.assertEqual(result["consumer_candidates"], [])
        self.assertEqual(result["cross_links"], 0)
        self.assertFalse(result["evidence"]["mechanic_verified"])
        self.assertEqual(result["evidence"]["terms"], {"bonus_rate": []})
        self.assertIn("不能判定废弃", "".join(result["limitations"]))

    def test_indirect_roles_cannot_verify_server_rule(self):
        self.lua("window/bag.lua", "show_tip(cfg.bonus_rate)")
        self.lua("messages/prize.lua", "self.bonus_rate = msg.bonus_rate or 0")
        self.lua("network.lua", "send_msg(cfg.bonus_rate)")
        self.lua("legacy/bonus.lua", "return cfg.bonus_rate")
        self.lua("unused.lua", "if false then return cfg.bonus_rate end")
        self.lua("init.lua", "self.bonus_rate = 0")
        self.lua("state.lua", 'return ME_MGR.query("bonus_rate")')
        self.lua("definition.lua", "function mgr:bonus_rate()\nend")
        out = self.root / "out"
        result = self.inspect(out=out)
        self.assertEqual(result["evidence"]["scope"], "indirect_only")
        self.assertEqual(result["evidence"]["server_rule"], "unknown")
        self.assertEqual(
            set(result["evidence"]["terms"]["bonus_rate"]),
            {
                "display",
                "remote_hint",
                "request",
                "legacy_hint",
                "write",
                "state",
                "definition",
            },
        )
        for file in ("evidence_bundle.json", "report.json"):
            report = json.loads((out / file).read_text(encoding="utf-8"))
            self.assertEqual(result["evidence"], report["evidence"])
        md = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("服务端规则未知", md)
        self.assertIn("messages/prize.lua:1", md)

    def test_mixed_terms_keep_independent_roles_and_line_numbers(self):
        self.lua("manager.lua", "--[[\nbonus_rate\n]]\nreturn cfg['bonus_rate'] == 8")
        self.lua("window/widget.lua", 'return get_config("other_key")')
        result = self.inspect("bonus_rate", "other_key", "missing_key")
        evidence = result["evidence"]
        self.assertEqual(evidence["scope"], "client_candidate")
        self.assertEqual(
            evidence["terms"],
            {
                "bonus_rate": ["reference"],
                "other_key": ["display"],
                "missing_key": [],
            },
        )
        self.assertEqual(result["consumer_candidates"][0]["line"], 4)
        self.assertFalse(evidence["mechanic_verified"])

    def test_duplicate_entities_variants_dynamic_shell_and_broken_exports(self):
        self.table("reward_old", {"9": {"name": "云纹箱", "bonus_rate": 98}})
        self.table("reward_new", {}, data_status="runtime_generated")
        self.table("reward_new_part1", [{"name": "云纹箱"}])
        (self.tables / "missing.json").write_text("{")
        self.build()
        result = ask(load_catalog(self.index), "云纹箱奖励")
        warnings = "".join(result["warnings"])
        for fragment in ("同名", "同系列", "runtime_generated", "不可读", "position"):
            self.assertIn(fragment, warnings)
        self.assertIn("不能证明", result["scope"])
        self.assertEqual(self.inspect(out=self.root / "out")["cross_links"], 0)

    def test_same_count_replaced_table_fails_closed(self):
        self.table("reward", {"7": {"name": "云纹箱", "bonus_rate": 99}})
        with self.assertRaisesRegex(XianError, "重建 catalog"):
            self.inspect()

    def test_descriptions_and_array_positions_are_not_entity_keys(self):
        self.table(
            "reward",
            {
                "7": {"name": "云纹箱"},
                "8": {"name": "锦囊", "desc": "可能开出云纹箱", "bonus_rate": 8},
            },
        )
        self.table("reward_part1", [{"id": 51, "name": "云纹箱"}, {"name": "云纹箱"}])
        self.build()
        matches = {t["table"]: t["keys"] for t in self.inspect()["config_matches"]}
        self.assertEqual(matches["reward.lua.json"], ["7"])
        self.assertEqual(matches["reward_part1.lua.json"], ["51", "position:1"])

    def test_unreadable_catalog_and_old_exports_do_not_silently_gain_authority(self):
        cat = load_catalog(self.index)
        cat["tables"][0].pop("sha256")
        (self.index / "catalog.json").write_text(json.dumps(cat), encoding="utf-8")
        (self.root / "build_report.json").write_text(json.dumps({**self.provenance, "ok": False}))
        warnings = "".join(self.inspect()["evidence"]["warnings"])
        self.assertIn("旧索引", warnings)
        self.assertIn("构建存在缺口", warnings)
        (self.root / "build_report.json").write_text("{")
        with self.assertRaisesRegex(XianError, "无法核对"):
            self.inspect()

    def test_provenance_conflicts_stop_the_join(self):
        with self.assertRaisesRegex(XianError, "渠道"):
            run_question("云纹箱", self.index, None, channel="zhengdao")
        other = self.root / "other"
        (other / "src").mkdir(parents=True)
        for key in ("channel", "version", "snapshot"):
            report = {**self.provenance, key: "other"}
            (other / "build_report.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(XianError, "来源冲突"):
                run_question("云纹箱", self.index, None, lua_root=other / "src")

    def test_brief_avoids_warehouse_reports_and_id_scans(self):
        self.lua("manager.lua", "return cfg.bonus_rate")
        with (
            patch("xian_skills.cli.main._warehouse", side_effect=AssertionError),
            patch("xian_skills.research.run.link_id", side_effect=AssertionError),
            redirect_stdout(io.StringIO()) as output,
        ):
            status = main(
                [
                    "research",
                    "run",
                    "--brief",
                    "--catalog",
                    str(self.index),
                    "--question",
                    "云纹箱",
                    "--term",
                    "bonus_rate",
                    "--json",
                ]
            )
        self.assertEqual(status, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["evidence"]["terms"]["bonus_rate"], ["reference"])
        self.assertNotIn("out", result)

    def test_partial_scan_is_reported(self):
        self.lua("many.lua", "use(cfg.bonus_rate)\n" * 10)
        (self.src / "broken.lua").write_bytes(b"\xff")
        result = self.inspect()
        warnings = "".join(result["evidence"]["warnings"])
        self.assertIn("抽样上限", warnings)
        self.assertIn("不可读", warnings)
