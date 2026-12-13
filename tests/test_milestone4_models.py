"""Synthetic unit tests for Milestone 4 (PVP full pipeline, skill assembly, farming simulator, battle extractor, tool config)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xian_skills.capture.battles import extract_combat_battles
from xian_skills.cli.main import main as cli_main
from xian_skills.config.model import load_config
from xian_skills.research.mijing import load_crit_coefficients
from xian_skills.research.pvp import (
    assemble_skill_multiplier,
    compare_builds,
    evaluate,
    quadratic_base_damage,
)
from xian_skills.research.sim_farm import simulate_mijing_farming


class PvpPipelineAndSkillAssemblyTests(unittest.TestCase):
    def test_quadratic_floor_and_marginal_build_comparison(self):
        # High defense triggers 30% floor: A=100, D=1000 -> A^2/(A+D)=9.09 < 30.0
        q_floor = quadratic_base_damage(100.0, 1000.0)
        self.assertTrue(q_floor["floor_triggered"])
        self.assertAlmostEqual(q_floor["base_damage"], 30.0, places=4)

        # Normal range above floor: A=1000, D=500 -> 1e6/1500 = 666.6667 > 300
        q_norm = quadratic_base_damage(1000.0, 500.0)
        self.assertFalse(q_norm["floor_triggered"])
        self.assertAlmostEqual(q_norm["base_damage"], 666.6667, places=3)

        base = {
            "attack": 8_000_000,
            "defense": 5_000_000,
            "hitrate": 600_000,
            "dodge": 400_000,
            "crit": 1_200_000,
            "crit_resist": 800_000,
            "my_dim": 200,
            "op_dim": 100,
            "dmg_bonus_percent": 140.0,
            "op_dmg_reduce_percent": 120.0,
            "classify_type": "shentong",
            "classify_bonus_percent": 30.0,
            "op_classify_reduce_percent": 10.0,
            "skill_multiplier": 5.0,
        }
        cmp_pierce = compare_builds(base, {"my_dim": 250})
        cmp_dmg = compare_builds(base, {"dmg_bonus_percent": 148.0})
        self.assertGreater(cmp_pierce["marginal_gain_percent"], 0.0)
        self.assertGreater(cmp_dmg["marginal_gain_percent"], 0.0)
        self.assertEqual(cmp_pierce["baseline"]["model_scope"], "full_damage_pipeline")
        self.assertIn("credibility", cmp_pierce["baseline"])

    def test_skill_multiplier_assembly_from_exported_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "skill.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "5119": {
                                "skill_id": 5119,
                                "name": "测试神通",
                                "type": "mp",
                                "skill_classify_type": "shentong",
                                "rank": 9,
                                "attack_scale": [4.0, 0.1],
                                "level_attack_scale": [
                                    {"level": 40, "val": 0.6},
                                    {"level": 60, "val": 0.8},
                                ],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            (tdir / "skill_addition_config.lua.json").write_text(
                json.dumps(
                    {
                        "data": [
                            {"id": 5119, "rank": 1, "mp_attack_scale": 0.1, "hp_attack_scale": 0},
                            {"id": 5119, "rank": 2, "mp_attack_scale": 0.25, "hp_attack_scale": 0},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (tdir / "skill_attenuation.lua.json").write_text(
                json.dumps({"data": {"4": {"level_diff": 4, "atten_coef": 0.9}}}),
                encoding="utf-8",
            )

            assembled = assemble_skill_multiplier(
                tdir,
                5119,
                skill_level=50,
                addition_rank=2,
                user_rank=13,  # diff = 4 -> 0.90
            )
            # linear = 4.0 + 49 * 0.1 = 8.9; milestone@40 = 0.6; addition@2 = 0.25 -> pre=9.75; * 0.9 = 8.775
            self.assertAlmostEqual(assembled["pre_attenuation_scale"], 9.75, places=5)
            self.assertAlmostEqual(assembled["attenuation_coef"], 0.9, places=5)
            self.assertAlmostEqual(assembled["final_skill_scale"], 8.775, places=5)

            ev = evaluate({"attack": 1000, "defense": 500, "tables_dir": str(tdir), "skill_id": 5119, "skill_level": 50, "addition_rank": 2, "user_rank": 13})
            self.assertAlmostEqual(ev["damage_pipeline"]["skill_final_multiplier"], 8.775, places=5)
            self.assertTrue(ev["experimental"])
            self.assertEqual(ev["evidence_class"]["quadratic_floor_and_multiplier_product"], "D")

    def test_mijing_reads_calc_coefficients_instead_of_only_builtins(self):
        with tempfile.TemporaryDirectory() as tmp:
            tab = Path(tmp)
            (tab / "calc.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "crit_coefficient_p": {"value": 0.5},
                            "crit_coefficient_q": {"value": 0.2},
                            "crit_range": {"value": [2, 40]},
                        }
                    }
                ),
                encoding="utf-8",
            )
            coef = load_crit_coefficients(tab)
            self.assertEqual(coef["evidence_class"], "A")
            self.assertEqual(coef["p"], 0.5)
            self.assertEqual(coef["q"], 0.2)
            self.assertAlmostEqual(coef["lo"], 0.02)
            self.assertAlmostEqual(coef["hi"], 0.40)
            builtin = load_crit_coefficients(None)
            self.assertEqual(builtin["source"], "builtin_default")


class SimFarmAndCaptureBattlesTests(unittest.TestCase):
    def test_sim_farm_throughput_and_saturation(self):
        slow = simulate_mijing_farming(duration_seconds=600, monster_hp=1000, dps_per_target=100, aoe_targets=4, spawn_capacity=6, respawn_interval=5.0)
        fast = simulate_mijing_farming(duration_seconds=600, monster_hp=1000, dps_per_target=5000, aoe_targets=6, spawn_capacity=6, respawn_interval=5.0)
        self.assertGreater(fast["kills_per_hour"], slow["kills_per_hour"])
        self.assertGreater(fast["idle_ratio"], slow["idle_ratio"])
        self.assertIn("credibility", fast)

    def test_extract_combat_battles_splits_and_masks_hex_rids(self):
        with tempfile.TemporaryDirectory() as tmp:
            jf = Path(tmp) / "pvp.jsonl"
            frames = [
                {"ts": 10.0, "msg": ["show_battle_start", {}]},
                {"ts": 10.1, "msg": ["appear", {"rid": "U06962831706C0016", "type": "user", "hp_max": 500000}]},
                {"ts": 10.2, "msg": ["attrib_update", ["U06962831706C0016", "mp_attack", 1, 99999, "equip"]]},
                {"ts": 10.3, "msg": ["attrib_update", ["U06962831706C0016", "mp_attack", 99999, 250000, "combat_user"]]},
                {"ts": 11.0, "msg": ["skill_hit", ["U06962831706C0016", 999001, 5119, "1001_player_pk1", 120000, 0, 0, [True]]]},
                {"ts": 12.0, "msg": ["show_battle_end", {}]},
            ]
            jf.write_text("\n".join(json.dumps(f) for f in frames) + "\n", encoding="utf-8")

            res = extract_combat_battles(jf)
            self.assertEqual(res["battle_count"], 1)
            self.assertTrue(res["ids_masked"])
            serialized = json.dumps(res, ensure_ascii=False)
            self.assertNotIn("U06962831706C0016", serialized)
            self.assertNotIn("1001_player_pk1", serialized)
            c0 = res["battles"][0]["combatants"][0]
            self.assertEqual(c0["panel"]["mp_attack"], 250000)
            self.assertEqual(c0["crits_dealt"], 1)
            self.assertEqual(c0["top_skills"][0][0], "5119")
            self.assertNotIn("999001", serialized)

    def test_cli_init_persists_external_tool_paths(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", XIAN_HOME=tmp, XIAN_DATA=str(Path(tmp) / "data")
        ):
            cfg_file = Path(tmp) / "config.json"
            code = cli_main(
                [
                    "--config",
                    str(cfg_file),
                    "--json",
                    "init",
                    "--data-dir",
                    str(Path(tmp) / "data"),
                    "--decompiler",
                    r"D:\tools\luajit-decompiler-v2.exe",
                    "--vgmstream",
                    r"D:\tools\vgmstream-cli.exe",
                    "--ffmpeg",
                    r"D:\tools\ffmpeg.exe",
                ]
            )
            self.assertEqual(code, 0)
            loaded = load_config(cfg_file)
            self.assertTrue(loaded.data["decompiler_path"].endswith("luajit-decompiler-v2.exe"))
            self.assertTrue(loaded.data["vgmstream_path"].endswith("vgmstream-cli.exe"))
            self.assertTrue(loaded.data["ffmpeg_path"].endswith("ffmpeg.exe"))


if __name__ == "__main__":
    unittest.main()
