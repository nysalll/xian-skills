"""Synthetic unit & complexity tests for Milestone 2 (updates audit, probes, NL routing, asset collisions)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from xian_skills.assets.export import _alloc_collision_free_path, detect_audio_extension
from xian_skills.assets.manifest import locate_assets
from xian_skills.cli.main import build_parser
from xian_skills.lua.probes import bytecode_grep, extract_functions
from xian_skills.query.ask import ask, build_catalog
from xian_skills.query.engine import search_text
from xian_skills.research.plan import plan
from xian_skills.research.run import run_question
from xian_skills.updates.logic_diff import diff_lua_logic
from xian_skills.updates.records import diff_table_tree


class UpdatesShardAndSuffixTests(unittest.TestCase):
    def test_suffix_drift_pairing_and_partn_shard_merge_eliminates_false_positives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left = root / "old"
            right = root / "new"
            left.mkdir()
            right.mkdir()

            # Simulate 2 shards of `reward` where inserting key "15" in shard 1 shifts key "20" into shard 2,
            # AND shard 2 suffers bytecode suffix drift (`reward_part2.lua_.lua.json` -> `reward_part2.lua!.lua.json`)!
            (left / "reward_part1.lua.json").write_text(
                json.dumps({"data": {"10": {"amount": 1}, "20": {"amount": 2}}}),
                encoding="utf-8",
            )
            (left / "reward_part2.lua_.lua.json").write_text(
                json.dumps({"data": {"30": {"amount": 3}}}),
                encoding="utf-8",
            )

            (right / "reward_part1.lua.json").write_text(
                json.dumps({"data": {"10": {"amount": 1}, "15": {"amount": 99}}}),
                encoding="utf-8",
            )
            (right / "reward_part2.lua!.lua.json").write_text(
                json.dumps({"data": {"20": {"amount": 2}, "30": {"amount": 3}}}),
                encoding="utf-8",
            )

            # Also a standalone suffix-drifted identical table (`icon_path.lua_.lua.json` -> `icon_path.lua!.lua.json`)
            (left / "icon_path.lua_.lua.json").write_text(json.dumps({"data": {"1": "a.png"}}), encoding="utf-8")
            (right / "icon_path.lua!.lua.json").write_text(json.dumps({"data": {"1": "a.png"}}), encoding="utf-8")

            rep = diff_table_tree(left, right, {"label": "old"}, {"label": "new"}, "same-channel")
            self.assertEqual(rep["summary"]["suffix_renamed_pairs"], 2)
            # Only 1 changed group (`reward.lua`), with exact net added=1 ("15"), removed=0, changed=0!
            self.assertEqual(len(rep["tables"]), 1)
            rw = rep["tables"][0]
            self.assertEqual(rw["table"], "reward.lua")
            self.assertEqual(rw["added"], 1)
            self.assertEqual(rw["removed"], 0)
            self.assertEqual(rw["changed"], 0)
            self.assertEqual(rw["added_ids"], ["15"])
            self.assertEqual(rw["shard_overlaps"], 0)

    def test_conflicting_shard_keys_are_not_a_clean_zero_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left = root / "old"
            right = root / "new"
            left.mkdir()
            right.mkdir()
            # Part 1 changes key 20, but part 2 still carries the old value. Last-wins would hide the edit.
            (left / "reward_part1.lua.json").write_text(json.dumps({"data": {"20": {"amount": 2}}}), encoding="utf-8")
            (left / "reward_part2.lua.json").write_text(json.dumps({"data": {"20": {"amount": 9}}}), encoding="utf-8")
            (right / "reward_part1.lua.json").write_text(json.dumps({"data": {"20": {"amount": 5}}}), encoding="utf-8")
            (right / "reward_part2.lua.json").write_text(json.dumps({"data": {"20": {"amount": 9}}}), encoding="utf-8")
            rep = diff_table_tree(left, right, {"label": "old"}, {"label": "new"}, "same-channel")
            self.assertEqual(len(rep["tables"]), 1)
            row = rep["tables"][0]
            self.assertEqual(row["status"], "shard_conflict")
            self.assertEqual(row["changed"], 0)
            self.assertIn("20", row["shard_conflict_ids"])

    def test_logic_diff_ignores_config_and_tracks_changed_functions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_lua = root / "old_lua"
            new_lua = root / "new_lua"
            (old_lua / "config_lua").mkdir(parents=True)
            (new_lua / "config_lua").mkdir(parents=True)
            (old_lua / "managers").mkdir(parents=True)
            (new_lua / "managers").mkdir(parents=True)

            # Config change must be ignored by `diff_lua_logic`
            (old_lua / "config_lua" / "item.lua").write_text("return {1}\n", encoding="utf-8")
            (new_lua / "config_lua" / "item.lua").write_text("return {1, 2}\n", encoding="utf-8")

            # Manager logic change with suffix drift
            (old_lua / "managers" / "tiandao_mgr.lua_.lua").write_text(
                "-- chunkname: @managers\\tiandao_mgr.lua_\n"
                "function M.calc_rank(rank)\n"
                "  return rank <= 256\n"
                "end\n",
                encoding="utf-8",
            )
            (new_lua / "managers" / "tiandao_mgr.lua!.lua").write_text(
                "-- chunkname: @managers\\tiandao_mgr.lua!\n"
                "function M.calc_rank(rank)\n"
                "  return rank <= 512\n"
                "end\n"
                "function M.new_helper()\n"
                "  return '晋级提示'\n"
                "end\n",
                encoding="utf-8",
            )

            rep = diff_lua_logic(old_lua, new_lua)
            self.assertEqual(rep["modified_count"], 1)
            mod = rep["modified"][0]
            self.assertEqual(mod["logical_path"], "managers/tiandao_mgr.lua")
            self.assertIn("M.calc_rank", mod["changed_functions"])
            self.assertIn("M.new_helper", mod["added_functions"])


class ProbesAndSearchTests(unittest.TestCase):
    def test_extract_functions_and_line_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            lua_f = Path(tmp) / "desc_mgr.lua"
            lua_f.write_text(
                "local M = {}\n\n"
                "function M.get_skill_desc(id, lv)\n"
                "  local scale = id * lv\n"
                "  return tostring(scale)\n"
                "end\n\n"
                "local function helper_internal(x)\n"
                "  return x + 1\n"
                "end\n",
                encoding="utf-8",
            )
            listed = extract_functions(lua_f)
            self.assertEqual(listed["function_count"], 2)

            extracted = extract_functions(lua_f, names=["get_skill_desc"])
            self.assertEqual(extracted["matched_count"], 1)
            self.assertEqual(extracted["functions"][0]["start_line"], 3)
            self.assertEqual(extracted["functions"][0]["end_line"], 6)
            self.assertIn("local scale", extracted["functions"][0]["code"])

            sliced = extract_functions(lua_f, line_range=(8, 10))
            self.assertIn("helper_internal", sliced["code"])

    def test_bc_grep_and_search_help_newline_splitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "probe.lua").write_bytes(b"prefix ashram_absorb_rate suffix")
            bc_res = bytecode_grep(root, "ashram_absorb_rate")
            self.assertEqual(bc_res["matched_files"], 1)

            # Long `helper_tip` line with embedded `\n`
            long_help = 'info = "' + ("无关段落A\\n" * 40) + "引魔香每小时最多触发上限说明\\n" + ("无关段落B\\n" * 40) + '"'
            (root / "helper_tip.lua").write_text(long_help + "\n", encoding="utf-8")
            s_res = search_text(root, "引魔香", context=0)
            self.assertEqual(s_res["count"], 1)
            self.assertEqual(s_res["matches"][0]["line"], 1)
            self.assertIn("引魔香每小时最多触发上限说明", s_res["matches"][0]["snippet"])
            self.assertLess(len(s_res["matches"][0]["snippet"]), 100)


class RoutingAndAssetTests(unittest.TestCase):
    def test_t6_benchmark_questions_and_valid_cli_plans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tables = root / "tables"
            tables.mkdir()
            for tname, sample_row in (
                ("talisman_mold.lua.json", {"1": {"name": "浑天印", "affix_id": 301}}),
                ("affix.lua.json", {"301": {"name": "神通增伤", "attrib": "shentong_damage"}}),
                ("attrib.lua.json", {"shentong_damage": {"name": "神通增伤", "pvp_weight": 10}}),
                ("helper_tip.lua.json", {"10": {"title": "铸宝说明", "info": "词条仅对常规战斗生效"}}),
                ("celebrity.lua.json", {"1": {"name": "白鹤童子"}}),
                ("celebrity_levels_part1.lua.json", {"1": {"exp": 100, "cost": [1001, 5]}}),
                ("gubao_levels.lua.json", {"1": {"star": 1, "cost": [2001, 10]}}),
                ("gubao_upgrade.lua.json", {"1": {"spirit": 1, "cost": [2002, 20]}}),
                ("temple.lua.json", {"1": {"name": "隐雾山", "incense_limit": 120}}),
                ("calc.lua.json", {"incense_max": {"value": 120}}),
            ):
                (tables / tname).write_text(json.dumps({"data": sample_row}, ensure_ascii=False), encoding="utf-8")

            build_catalog(tables, root / "catalog", {"channel": "official", "version": "1.0.1", "snapshot": "s1"})
            cat = json.loads((root / "catalog" / "catalog.json").read_text(encoding="utf-8"))

            questions = [
                "本命铸宝词条对小世界和仙术生不生效？",
                "仙友系统的好感度等级消耗怎么算？",
                "古宝升星和注灵性价比哪个高？",
                "秘境刷怪引魔香1小时上限是多少？",
            ]
            parser = build_parser()
            for q in questions:
                ans = ask(cat, q)
                self.assertGreater(len(ans["table_hits"]), 0, f"Zero table hits for: {q}")
                pl = plan(q, index_dir="idx", tables_dir="tbl", lua_dir="lua", catalog_path="cat")
                for step in pl["steps"]:
                    cmd = step["command"]
                    # Verify every `xian query` command in `plan()` includes `--index`, `--catalog`, `--table`, or `--link`!
                    if cmd.startswith("xian query "):
                        self.assertTrue(
                            any(flag in cmd for flag in ("--index", "--catalog", "--table", "--link")),
                            f"Invalid xian query command in plan: {cmd}",
                        )

            # Verify `run_question` produces `evidence_bundle.json` with real inspected table rows
            run_res = run_question(questions[1], root / "catalog", root / "out_study")
            self.assertTrue(Path(run_res["evidence_bundle"]).is_file())
            bundle = json.loads(Path(run_res["evidence_bundle"]).read_text(encoding="utf-8"))
            self.assertGreater(len(bundle["table_inspections"]), 0)

    def test_assets_locate_and_collision_free_naming(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bdir = root / "Bundle"
            bdir.mkdir()
            (bdir / "ui_icons_item.unity3d").write_bytes(b"dummy")
            man = {
                "bundles": [{"name": "ui_icons_item.unity3d"}],
                "assets": {"Assets/UI/Icons/ItemNew/N757000.png": 0},
            }
            (root / "assets_manifest.json").write_text(json.dumps(man), encoding="utf-8")

            loc = locate_assets("N757000", manifest_path=root, bundle_dir=bdir)
            self.assertEqual(loc["matched_count"], 1)
            self.assertEqual(loc["hits"][0]["bundle_name"], "ui_icons_item.unity3d")
            self.assertTrue(loc["hits"][0]["local_bundle_path"].endswith("ui_icons_item.unity3d"))

            seen: dict[Path, str] = {}
            out_dir = root / "exp"
            p1, s1 = _alloc_collision_free_path(out_dir, "common_bg", ".png", "bundleA", 10, "aaaa1111bbbb2222", seen)
            p1.write_bytes(b"imgA")
            p2, s2 = _alloc_collision_free_path(out_dir, "common_bg", ".png", "bundleB", 20, "cccc3333dddd4444", seen)
            p2.write_bytes(b"imgB")
            self.assertEqual(s1, "primary")
            self.assertEqual(s2, "disambiguated_collision")
            self.assertNotEqual(p1, p2)
            self.assertEqual(len(list(out_dir.glob("*.png"))), 2)

            self.assertEqual(detect_audio_extension(b"RIFF\x00\x00\x00\x00WAVEfmt "), ".wav")
            self.assertEqual(detect_audio_extension(b"OggS\x00\x02"), ".ogg")
            self.assertEqual(detect_audio_extension(b"FSB5\x01\x00"), ".fsb")


if __name__ == "__main__":
    unittest.main()
