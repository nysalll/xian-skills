"""Synthetic cases: upgrades with similar names need different tables and readers."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from xian_skills.cli.main import main
from xian_skills.errors import XianError
from xian_skills.query.ask import ask, build_catalog, load_catalog
from xian_skills.research.plan import plan
from xian_skills.research.pvp import assemble_skill_multiplier
from xian_skills.research.run import run_question
from xian_skills.research.training import compare_training, training_steps


class ResearchEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tables = self.root / "tables"
        self.tables.mkdir()
        self.skill = {"name": "测试云诀", "type": "mp", "attack_scale": "test_curve"}
        self.rows = [
            {
                "skill_id": 17,
                "level": lv,
                "hp_attack_scale": 8,
                "mp_attack_scale": lv / 10,
                "cost": [{"class_id": 22, "amount": lv}],
                "skill_level_require": lv * 5,
            }
            for lv in (3, 1, 2)
        ]
        self.rows[1].update(is_node=True, attack_scale=1)
        self.rows[2].update(is_node=True, attack_scale=3)
        self.rows[0].update(attack_scale=999, apply_status={"id": 4})
        self.write("skill.json", {"17": self.skill})
        self.write("skill_training.lua.json", self.rows)
        self.write(
            "skill_addition_config.lua.json",
            [{"id": 17, "rank": 1, "mp_attack_scale": 0.5, "hp_attack_scale": 99}],
        )

    def write(self, name, data):
        (self.tables / name).write_text(json.dumps({"data": data}), encoding="utf-8")

    def test_cli_charges_only_new_levels_and_replaces_node(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(
                main(
                    [
                        "research",
                        "training",
                        "--skill-id",
                        "17",
                        "--tables",
                        str(self.tables),
                        "--from-level",
                        "1",
                        "--to-level",
                        "3",
                        "--json",
                    ]
                ),
                0,
            )
        result = json.loads(output.getvalue())
        self.assertEqual(result["before"], 1.1)
        self.assertEqual(result["after"], 3.3)
        self.assertEqual(result["cost_by_item"], {"22": 5})
        self.assertEqual([s["gain"] for s in result["steps"]], [2.1, 0.1])
        self.assertEqual(result["steps"][1]["node_level"], 2)
        self.assertTrue(result["steps"][1]["has_status"])
        self.assertEqual(result["steps"][1]["skill_level_require"], 15)
        self.assertEqual(training_steps(self.rows, 17, "hp", 1)[0]["training_bonus"], 9)

    def test_unresolved_data_is_not_zero(self):
        self.rows[0]["cost"] = [{"other": 5}]
        self.write("skill_training.lua.json", self.rows)
        report = compare_training(self.tables, 17, 0, 3)
        self.assertIsNone(report["cost_by_item"])
        self.assertEqual(report["unknown_cost_levels"], [3])
        for rows in (self.rows[:2], self.rows + [dict(self.rows[1], attack_scale=10)]):
            with self.assertRaises(XianError):
                training_steps(rows, 17, "mp", 3)
        with self.assertRaises(XianError):
            training_steps(self.rows, 17, "hpmp", 2)
        with self.assertRaises(XianError):
            compare_training(self.tables, 17, 3, 3)

    def test_skill_curve_and_ascension_are_independent(self):
        with self.assertRaises(XianError):
            assemble_skill_multiplier(self.tables, 17, skill_level=2)
        self.write("curve.json", [{"test_curve": 2}, {"test_curve": 5}])
        result = assemble_skill_multiplier(self.tables, 17, skill_level=2, addition_rank=1)
        self.assertEqual(result["pre_attenuation_scale"], 5.5)
        with self.assertRaises(XianError):
            assemble_skill_multiplier(self.tables, 17, addition_rank=2)

    def test_ambiguous_export_is_not_resolved_by_filename_order(self):
        self.write("skill_training.lua.old.json", self.rows[:1])
        with self.assertRaisesRegex(XianError, "多份候选表"):
            compare_training(self.tables, 17, 1, 3)

    def test_training_query_finds_consumer_instead_of_generated_declarations(self):
        index = self.root / "index"
        build_catalog(self.tables, index, {"channel": "official", "version": "test"})
        question = "神通测试云诀研习消耗和倍率有什么变化？"
        hits = ask(load_catalog(index), question)
        self.assertEqual(hits["name_hits"][0]["id"], "17")
        self.assertIn("skill_training.lua.json", [t["table"] for t in hits["table_hits"][:2]])
        self.assertNotIn("skill_addition", hits["topic_tokens"])
        self.assertEqual(plan(question)["tags"], ["training"])
        partial = run_question(question, index, self.root / "partial")
        self.assertFalse(partial["consumer_candidates"])
        self.assertIn("缺少对应版本的业务源码", " ".join(partial["limitations"]))
        src = self.root / "src"
        (src / "config_lua").mkdir(parents=True)
        (src / "config_lua" / "skill.lua").write_text("skill_training = {}\n" * 10)
        (src / "reader.lua").write_text("function get_trainable_skill_attack_scale()\nend\n")
        report = run_question(question, index, self.root / "out")
        self.assertEqual({r["file"] for r in report["consumer_candidates"]}, {"reader.lua"})
        self.assertIn("reader.lua:1", (self.root / "out/report.md").read_text(encoding="utf-8"))
        with self.assertRaises(XianError):
            run_question(question, index, self.root / "out", lua_root=self.root / "missing")

    def test_logic_changes_need_both_sides(self):
        result = plan("更新后心魔的判断有什么变化？")
        self.assertIn("in_demon_punish", result["consumer_terms"])
        self.assertTrue(any(s["command"].startswith("xian updates logic-diff") for s in result["steps"]))

    def test_red_dot_and_confirmation_are_separate_evidence(self):
        self.write("calc.json", {"common_bodydraw_switch_item": {"amount": 1}})
        index = self.root / "index"
        build_catalog(self.tables, index, {"channel": "zhengdao", "version": "test"})
        src = self.root / "src"
        src.mkdir()
        (src / "notice.lua").write_text("return permanent and not tags.common_bodydraw_new\n")
        (src / "confirm.lua").write_text(
            "function switch_bodydraw_common()\n return count >= calc.common_bodydraw_switch_item.amount\nend"
        )
        result = run_question("灵画都亮红点了，怎么还点不了睛？", index, self.root / "out")
        self.assertEqual(
            {(hit["file"], hit["line"]) for hit in result["consumer_candidates"]},
            {("notice.lua", 1), ("confirm.lua", 1), ("confirm.lua", 2)},
        )

    def test_scope_question_follows_the_triggered_skill(self):
        result = plan("神霄龙界的天罚由神通触发，那它吃神通增伤还是投影增伤？")
        self.assertEqual(result["tags"], ["affix_scope"])
        self.assertIn("thunder_skill", result["consumer_terms"])
        self.assertIn("benyuan_style_config", result["topic_tokens"])
        self.assertFalse(any("hitrate" in step["command"] for step in result["steps"]))
