"""Synthetic unit & complexity tests for Milestone 1 core capabilities.

Contains ZERO game assets, ZERO real captures, and ZERO personal research conclusions.
"""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

from xian_skills.cli.main import main
from xian_skills.client.sync import (
    import_directory,
    inspect_snapshot_completeness,
    is_excluded_external_file,
    normalize_apk_asset_rel,
    parse_pm_paths,
    sync_device,
)
from subprocess import CompletedProcess as ProcResult
from xian_skills.errors import XianError
from xian_skills.events.analyze import analyze as analyze_events, compute_pity_expectation
from xian_skills.lua.decompile import compute_decompile_cache_key, decompile_tree
from xian_skills.lua.decrypt import normalize_logical_leaf, normalize_lua_identity, xor_m71
from xian_skills.lua.diagnostics import check_corpus_completeness
from xian_skills.lua.pipeline import build_index, export_tree
from xian_skills.lua.workspace import unpack_dual_arch_bytecode
from xian_skills.protocol.redact import mask_rid, redact
from xian_skills.research.mijing import invert_attack, summarize_jsonl
from xian_skills.storage.warehouse import Warehouse


def _fake_lj_bytecode(chunk_path: str, payload: bytes = b"body") -> bytes:
    raw_name = chunk_path.encode("utf-8")
    return b"\x1bLJ\x02\x08" + bytes([len(raw_name)]) + raw_name + b"_" + payload


class ClientDualSourceTests(unittest.TestCase):
    def test_pm_paths_and_exclusion_filters(self):
        out = "package:/data/app/~~abc/com.leiting.xian-1/base.apk\npackage:/data/app/~~abc/com.leiting.xian-1/split_config.arm64_v8a.apk\n"
        self.assertEqual(
            parse_pm_paths(out),
            [
                "/data/app/~~abc/com.leiting.xian-1/base.apk",
                "/data/app/~~abc/com.leiting.xian-1/split_config.arm64_v8a.apk",
            ],
        )
        self.assertEqual(normalize_apk_asset_rel("assets/Lua64/lua64_a.unity3d"), "Lua64/lua64_a.unity3d")
        self.assertEqual(normalize_apk_asset_rel("assets/bin/Data/boot.config"), "")
        self.assertEqual(normalize_apk_asset_rel("classes.dex"), "")
        self.assertTrue(is_excluded_external_file(".pangle_d/cache.bin")[0])
        self.assertTrue(is_excluded_external_file("save_data_1001_U123456789.lua")[0])
        self.assertFalse(is_excluded_external_file("Lua64/lua64_config_lua_a.unity3d")[0])

    def test_import_dual_source_hotfix_overrides_apk_and_inspect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            apk_path = root / "base.apk"
            hotfix_dir = root / "files"
            (hotfix_dir / "Lua64").mkdir(parents=True)
            (hotfix_dir / "Lua32").mkdir(parents=True)
            (hotfix_dir / "res").mkdir(parents=True)

            with zipfile.ZipFile(apk_path, "w") as zf:
                zf.writestr("assets/version.txt", "1.0.100\n1.0.100\n")
                zf.writestr("assets/Lua64/shared.unity3d", b"apk_old_shared")
                zf.writestr("assets/Lua64/apk_only.unity3d", b"apk_base_only")
                zf.writestr("assets/Lua32/lua32_only.unity3d", b"apk_lua32_only")
                zf.writestr("assets/res/icon.unity3d", b"apk_icon")
                zf.writestr("classes.dex", b"ignored_dex")

            (hotfix_dir / "version.txt").write_text("1.0.100\n1.0.200\n", encoding="utf-8")
            (hotfix_dir / "Lua64" / "shared.unity3d").write_bytes(b"hotfix_new_shared")
            (hotfix_dir / "Lua64" / "hotfix_only.unity3d").write_bytes(b"hotfix_added")
            # Personal save data & SDK cache must be auto-excluded
            (hotfix_dir / "save_data_99_U987654321.lua").write_text("secret", encoding="utf-8")
            (hotfix_dir / ".pangle_d").mkdir()
            (hotfix_dir / ".pangle_d" / "ad.tmp").write_bytes(b"ad")

            wh = Warehouse(root / "warehouse")
            res = import_directory(wh, "official", "auto", root)
            self.assertEqual(res["version"], "1.0.200")
            self.assertTrue(res["complete"])
            self.assertEqual(res["source_summary"]["overridden_apk_files"], 2)  # version.txt + Lua64/shared.unity3d

            manifest = wh.read_snapshot("official", res["id"])
            by_rel = {f["rel"]: f for f in manifest["files"]}
            self.assertIn("Lua64/apk_only.unity3d", by_rel)
            self.assertEqual(by_rel["Lua64/apk_only.unity3d"]["origin"], "apk_base")
            self.assertEqual(by_rel["Lua64/shared.unity3d"]["origin"], "hotfix")
            self.assertTrue(by_rel["Lua64/shared.unity3d"]["overrode_apk"])
            self.assertEqual(wh.blob_path(by_rel["Lua64/shared.unity3d"]["sha256"]).read_bytes(), b"hotfix_new_shared")
            self.assertNotIn("save_data_99_U987654321.lua", by_rel)

            inspected = inspect_snapshot_completeness(manifest)
            self.assertTrue(inspected["dual_source_verified"])
            self.assertTrue(inspected["has_apk_base"])
            self.assertTrue(inspected["has_hotfix"])

    def test_sync_unreadable_scoped_storage_marks_incomplete_and_fails_honestly(self):
        with tempfile.TemporaryDirectory() as tmp:
            wh = Warehouse(Path(tmp) / "wh")
            adb = MagicMock()
            adb.serial = "127.0.0.1:7555"
            adb.identity.return_value = {"code": 0, "id": "uid=2000(shell)", "root": False, "error": ""}

            def fake_shell(cmd, timeout=30):
                if "pm path" in cmd:
                    return ProcResult(["adb"], 0, "package:/data/app/com.leiting.xian/base.apk\n", "")
                if "ls -d" in cmd or "find . -type f" in cmd or "cat " in cmd:
                    return ProcResult(["adb"], 1, "", "Permission denied (Scoped Storage)")
                return ProcResult(["adb"], 0, "", "")

            def fake_pull(remote, local, timeout=180, allow_empty=False):
                with zipfile.ZipFile(local, "w") as zf:
                    zf.writestr("assets/version.txt", "1.0.100\n")
                    zf.writestr("assets/Lua64/base_only.unity3d", b"apk_data")
                return Path(local)

            adb.shell.side_effect = fake_shell
            adb.pull.side_effect = fake_pull
            with self.assertRaises(XianError) as ctx:
                sync_device(adb, wh, "official", "com.leiting.xian", yes=True)
            self.assertEqual(ctx.exception.code, 3)
            snaps = wh.list_snapshots("official")
            self.assertEqual(len(snaps), 1)
            self.assertFalse(snaps[0]["complete"])
            self.assertTrue(snaps[0]["incomplete"])
            full_manifest = wh.read_snapshot("official", snaps[0]["id"])
            self.assertIn("hotfix_external_files", full_manifest["missing_sources"])


class LuaPipelineComplexityTests(unittest.TestCase):
    def test_logical_leaf_canonicalization_and_subdir_preservation(self):
        self.assertEqual(normalize_logical_leaf("skill.lua_.lua"), "skill.lua")
        self.assertEqual(normalize_logical_leaf("calc.lua!.lua"), "calc.lua")
        self.assertEqual(normalize_logical_leaf("desc_mgr.luaP.lua"), "desc_mgr.lua")
        self.assertEqual(normalize_logical_leaf("combat_mgr.lua&.lua"), "combat_mgr.lua")

        id_pet = normalize_lua_identity({"path": r"@managers\pet\init.lua"}, "init.lua.bytes")
        id_pk = normalize_lua_identity({"path": r"@managers\room_pk\init.lua"}, "init.lua.bytes")
        self.assertEqual(id_pet["logical_rel"], "managers/pet/init.lua")
        self.assertEqual(id_pk["logical_rel"], "managers/room_pk/init.lua")
        self.assertNotEqual(id_pet["logical_rel"], id_pk["logical_rel"])

        id_cfg = normalize_lua_identity({"path": r"@config_lua\skill.lua_"}, "skill.lua.bytes")
        self.assertEqual(id_cfg["logical_rel"], "config_lua/skill.lua")

    def test_dual_arch_unpack_hotfix_script_override_and_lua32_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            bc_out = Path(tmp) / "bc"
            # Mock `extract_textassets_bytes` via `unittest.mock.patch` to avoid requiring Unity AssetBundle binary fixtures
            from unittest.mock import patch

            bundle_contents = {
                "hotfix_bundle.unity3d": [
                    ("dynamic_gift_pack.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\dynamic_gift_pack.lua", b"NEW_HOTFIX"))),
                    ("skill.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\skill.lua", b"LUA64_SKILL"))),
                ],
                "apk_repackaged_bundle.unity3d": [
                    # Repackaged under a different bundle name in APK base — must NOT overwrite hotfix!
                    ("dynamic_gift_pack.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\dynamic_gift_pack.lua", b"OLD_APK"))),
                    ("celebrity.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\celebrity.lua", b"APK_ONLY_CFG"))),
                ],
                "lua32_bundle.unity3d": [
                    # Duplicate of Lua64 `skill.lua` -> must be dropped!
                    ("skill.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\skill.lua", b"LUA32_DUP"))),
                    # Exclusive to Lua32 -> must be kept!
                    ("temple_refresh_new_part1.lua.bytes", xor_m71(_fake_lj_bytecode(r"@config_lua\temple_refresh_new_part1.lua", b"LUA32_ONLY"))),
                ],
            }

            lua64_bundles = [
                {"rel": "Lua64/hotfix_bundle.unity3d", "name": "hotfix_bundle.unity3d", "origin": "hotfix", "sha256": "", "loader": lambda: b"h"},
                {"rel": "Lua64/apk_repackaged_bundle.unity3d", "name": "apk_repackaged_bundle.unity3d", "origin": "apk_base", "sha256": "", "loader": lambda: b"a"},
            ]
            lua32_bundles = [
                {"rel": "Lua32/lua32_bundle.unity3d", "name": "lua32_bundle.unity3d", "origin": "apk_base", "sha256": "", "loader": lambda: b"l32"},
            ]

            with patch("xian_skills.lua.workspace.extract_textassets_bytes", side_effect=lambda _raw, bundle_label="": bundle_contents[bundle_label]):
                res = unpack_dual_arch_bytecode(lua64_bundles, lua32_bundles, bc_out)

            stats = res["stats"]
            self.assertEqual(stats["lua64_apk_overridden_by_hotfix_script"], 1)
            self.assertEqual(stats["lua32_duplicates_dropped"], 1)
            self.assertEqual(stats["lua32_only_kept"], 1)
            self.assertIn(b"NEW_HOTFIX", (bc_out / "config_lua" / "dynamic_gift_pack.lua").read_bytes())
            self.assertTrue((bc_out / "config_lua" / "celebrity.lua").is_file())
            self.assertTrue((bc_out / "config_lua" / "temple_refresh_new_part1.lua").is_file())

    def test_config_lua_isolation_rejects_manager_modules_and_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "flat_dir"
            out = root / "tables"
            src.mkdir()

            # A manager script that happens to return a module table at EOF (the exact T5a bug!)
            mgr_code = (
                "-- chunkname: @managers\\pet_mgr.lua\n"
                "declare_module('PET_MGR')\n"
                "local M = { version = 1, max_pets = 6 }\n"
                "return M\n"
            )
            cfg_code_v1 = (
                "-- chunkname: @config_lua\\item_part1.lua\n"
                "return { [1001] = { name = '灵石', rarity = 1 }, [1002] = { name = '神玉', special_tag = 'rare' } }\n"
            )
            cfg_code_v2 = (
                "-- chunkname: @config_lua\\item_part1.lua\n"
                "return { [1001] = { name = '极品灵石', rarity = 5 } }\n"
            )
            obsolete_cfg = "-- chunkname: @config_lua\\old_removed.lua\nreturn { [1] = { name = '旧表' } }\n"

            (src / "pet_mgr.lua").write_text(mgr_code, encoding="utf-8")
            (src / "item_part1.lua").write_text(cfg_code_v1, encoding="utf-8")
            (src / "old_removed.lua").write_text(obsolete_cfg, encoding="utf-8")

            r1 = export_tree(src, out)
            self.assertEqual(r1["ok"], 2)
            self.assertEqual(r1["non_config_module_skipped"], 1)
            self.assertFalse((out / "pet_mgr.lua.json").exists())
            self.assertTrue((out / "item_part1.lua.json").is_file())

            # Full-record sparse field union check (`special_tag` only exists on record 1002!)
            idx = build_index(src, out, root / "index")
            tbl_meta = next(t for t in json.loads((root / "index" / "master_index.json").read_text(encoding="utf-8"))["tables"] if "item_part1" in t["rel"])
            self.assertIn("special_tag", tbl_meta["fields"])
            self.assertEqual(tbl_meta["shard_group"], "item")
            self.assertEqual(tbl_meta["shard_index"], 1)

            # Edit `item_part1.lua` and delete `old_removed.lua` -> cache MUST invalidate changed file and delete stale JSON!
            (src / "item_part1.lua").write_text(cfg_code_v2, encoding="utf-8")
            (src / "old_removed.lua").unlink()
            r2 = export_tree(src, out)
            self.assertEqual(r2["ok"], 1)
            self.assertEqual(r2["reexported_changed"], 1)
            self.assertEqual(r2["stale_removed"], 1)
            self.assertFalse((out / "old_removed.lua.json").exists())
            updated_data = json.loads((out / "item_part1.lua.json").read_text(encoding="utf-8"))["data"]
            self.assertEqual(updated_data["1001"]["name"], "极品灵石")

            # Normalized names that collapse to one stem must not overwrite each other silently.
            cfg = root / "cfg" / "config_lua"
            cfg.mkdir(parents=True)
            (cfg / "item.lua").write_text("return { [1] = { name = 'short' } }\n", encoding="utf-8")
            (cfg / "item__other.lua").write_text(
                "return { [1] = { name = 'longer-body', note = '" + ("x" * 80) + "' } }\n",
                encoding="utf-8",
            )
            clash_out = root / "clash"
            clash = export_tree(cfg.parent, clash_out)
            self.assertGreaterEqual(clash["logical_collisions"], 1)
            self.assertEqual(clash["dropped_larger_count"], 0)
            kept = json.loads((clash_out / "item.lua.json").read_text(encoding="utf-8"))["data"]
            self.assertEqual(kept["1"]["name"], "longer-body")

    def test_decompile_plaintext_cache_and_stale_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bc = root / "bc"
            dec = root / "dec"
            bc.mkdir()
            (bc / "a.lua").write_text("return { x = 1 }\n", encoding="utf-8")
            (bc / "b.lua").write_text("return { x = 2 }\n", encoding="utf-8")

            res1 = decompile_tree(bc, dec, Path(""))
            self.assertEqual(res1["copied"], 2)
            self.assertEqual(res1["fail"], 0)
            # Modify `a.lua` and delete `b.lua`
            (bc / "a.lua").write_text("return { x = 99 }\n", encoding="utf-8")
            (bc / "b.lua").unlink()

            res2 = decompile_tree(bc, dec, Path(""))
            self.assertEqual(res2["copied"], 1)
            self.assertEqual(res2["recompiled_changed"], 1)
            self.assertEqual(res2["stale_removed"], 1)
            self.assertFalse((dec / "b.lua").exists())
            self.assertIn("99", (dec / "a.lua").read_text(encoding="utf-8"))
            self.assertNotEqual(
                compute_decompile_cache_key("sha_a", "dec_v1"),
                compute_decompile_cache_key("sha_b", "dec_v1"),
            )


class MijingAndProtocolTests(unittest.TestCase):
    def test_redact_preserves_game_ticket_and_masks_player_rid(self):
        cleaned = redact({"ticket": 12, "auth_ticket": "secret_tk", "login_ticket": "secret2", "password": "pw"})
        self.assertEqual(cleaned["ticket"], 12)
        self.assertEqual(cleaned["auth_ticket"], "[redacted]")
        self.assertEqual(cleaned["login_ticket"], "[redacted]")
        self.assertEqual(cleaned["password"], "[redacted]")
        self.assertEqual(mask_rid("U192837465"), "U1…65")
        self.assertEqual(mask_rid("me"), "me")

    def test_mijing_scientific_inversion_and_pvp_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tables = root / "tables"
            tables.mkdir()
            # Exported `skill.lua.json`: 2001 is `shentong`, 9001 is `talisman` (non-shentong, 0% crit!), 4700 is skip
            skill_payload = {
                "data": {
                    "2001": {"class_id": 2001, "name": "天雷咒", "classify": "shentong"},
                    "9001": {"class_id": 9001, "name": "本命法宝", "classify": "talisman"},
                    "4700": {"class_id": 4700, "name": "飞剑指令", "classify": "shentong"},
                    "3000": {"class_id": 3000, "name": "怪物普攻", "classify": "shentong"},
                }
            }
            (tables / "skill.lua.json").write_text(json.dumps(skill_payload), encoding="utf-8")

            cap = root / "cap.jsonl"
            events = [
                # Two realm sub-tiers of monsters (level_hp 35 vs 36)
                {"ts": 1.0, "msg": ["appear", {"rid": "M101", "type": "monster", "name": "玄甲妖", "class_id": 501, "level_hp": 35, "hp_max": 100000}]},
                {"ts": 1.1, "msg": ["appear", {"rid": "M102", "type": "monster", "name": "玄甲妖", "class_id": 501, "level_hp": 36, "hp_max": 150000}]},
                # Non-combat_user sub-channel noise (must be ignored!) + true `combat_user` crit & defense
                {"ts": 1.2, "msg": ["attrib_update", ["U123456789", "crit_chance", 0, 50, "equip"]]},
                {"ts": 1.3, "msg": ["attrib_update", ["U123456789", "crit_chance", 0, 10000, "combat_user"]]},
                {"ts": 1.4, "msg": ["attrib_update", ["U123456789", "hp_defense", 0, 6000, "combat_user"]]},
            ]
            # 10 shentong hits (3 crits = 30%), plus 20 talisman hits (0 crits) & 5 skill-4700 hits (0 crits) that MUST be filtered out!
            for i in range(10):
                events.append({"ts": 2.0 + i * 0.1, "msg": ["skill_hit", ["U123456789", 1, 2001, "M101", 5000, 0, 0, [i < 3]]]})
            for i in range(20):
                events.append({"ts": 4.0 + i * 0.1, "msg": ["skill_hit", ["U123456789", 1, 9001, "M101", 2000, 0, 0, [False]]]})
            for i in range(5):
                events.append({"ts": 7.0 + i * 0.1, "msg": ["skill_hit", ["U123456789", 1, 4700, "M101", 1000, 0, 0, [False]]]})
            # Monster normal attack `sid == 3000`: true monster atk = 4000 against D = 6000 -> d = 4000^2 / (4000 + 6000) = 1600
            for i in range(5):
                events.append({"ts": 9.0 + i * 0.1, "msg": ["skill_hit", ["M101", 1, 3000, "U123456789", 1600, 0, 0, [False]]]})

            cap.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")

            report = summarize_jsonl(cap, skills_source=tables, strict_scene=True)
            self.assertEqual(report["player"], "U1…89")
            self.assertTrue(report["player_redacted"])
            self.assertEqual(report["player_crit_median"], 10000.0)
            self.assertEqual(report["hits"], 10)
            self.assertEqual(report["crits"], 3)
            self.assertEqual(report["filtering"]["non_shentong_filtered"], 20)
            self.assertEqual(report["filtering"]["skip_skill_filtered"], 5)
            self.assertEqual(len(report["appear_groups"]), 2)  # 35 and 36 kept distinct!
            self.assertAlmostEqual(report["monster_aa"][0]["atk_quad"], 4000.0, places=2)
            self.assertAlmostEqual(invert_attack(1600, 6000), 4000.0, places=2)
            self.assertIsNotNone(report["monster_crit"][0]["R_upper"])
            self.assertIsNotNone(report["monster_crit"][0]["c_cap_upper"])

            # PVP duel scene MUST be rejected by `xian research mijing`!
            pvp_cap = root / "pvp_duel.jsonl"
            pvp_events = [
                {"ts": 1.0, "msg": ["appear", {"rid": "U111111111", "type": "user", "name": "甲"}]},
                {"ts": 1.1, "msg": ["appear", {"rid": "U222222222", "type": "user", "name": "乙"}]},
                {"ts": 2.0, "msg": ["skill_hit", ["U111111111", 1, 2001, "U222222222", 8000, 0, 0, [True]]]},
            ]
            pvp_cap.write_text("\n".join(json.dumps(e) for e in pvp_events), encoding="utf-8")
            with self.assertRaises(XianError) as ctx:
                summarize_jsonl(pvp_cap, skills_source=tables, strict_scene=True)
            self.assertEqual(ctx.exception.payload["scene_check"]["scene_type"], "pvp_duel")
            self.assertIsNone(ctx.exception.payload["resist_estimate"])

            # Summons typed as monster, with mirror rids, must not be inverted as mijing mobs.
            summon_cap = root / "pvp_summon.jsonl"
            summon_events = [
                {"ts": 1.0, "msg": ["show_battle_start", {}]},
                {"ts": 1.1, "msg": ["appear", {"rid": "U111111111", "type": "user", "name": "甲"}]},
                {"ts": 1.2, "msg": ["appear", {"rid": "M9_player_pk1", "type": "monster", "name": "召唤物", "class_id": 9, "level_hp": 1, "hp_max": 999999}]},
                {"ts": 2.0, "msg": ["skill_hit", ["U111111111", 7, 2001, "M9_player_pk1", 8000, 0, 0, [True]]]},
            ]
            summon_cap.write_text("\n".join(json.dumps(e) for e in summon_events), encoding="utf-8")
            with self.assertRaises(XianError) as summon_ctx:
                summarize_jsonl(summon_cap, skills_source=tables, strict_scene=True)
            self.assertEqual(summon_ctx.exception.payload["scene_check"]["scene_type"], "pvp_duel")
            self.assertIsNone(summon_ctx.exception.payload["resist_estimate"])


class EventsComplexityTests(unittest.TestCase):
    def test_foreign_key_rewards_periods_pity_and_gift_triggers(self):
        with tempfile.TemporaryDirectory() as tmp:
            tables = Path(tmp) / "tables"
            tables.mkdir()

            (tables / "item.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "70001": {"class_id": 70001, "name": "测试抽奖令"},
                            "70002": {"class_id": 70002, "name": "极品至宝碎片"},
                            "70003": {"class_id": 70003, "name": "灵尘"},
                            "73004": {"class_id": 73004, "name": "功法点"},
                        }
                    }
                ),
                encoding="utf-8",
            )
            (tables / "reward_part1.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "pool_weighted_1": [
                                {"data": {"class_id": 70002}, "amount": 20, "weight": 10, "is_big_reward": 1},
                                {"data": {"class_id": 70003}, "amount": 100, "weight": 90},
                            ],
                            "self_choose_box_1": [
                                {"data": {"class_id": 70002}, "amount": 5},
                                {"data": {"class_id": 73004}, "amount": 200},
                            ],
                            "fixed_sign_1": [
                                {"data": {"class_id": 70001}, "amount": 2},
                            ],
                        }
                    }
                ),
                encoding="utf-8",
            )
            # Two historical periods: MUST NOT sum `fixed_sign_1` across period 1 and period 2!
            (tables / "test_lottery_activity.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "1": {"times": 1, "open_time": "202601010800", "free_reward": "fixed_sign_1", "pool_reward": ["pool_weighted_1", "self_choose_box_1"], "guarantee_num": 100},
                            "2": {"times": 2, "open_time": "202602010800", "free_reward": "fixed_sign_1", "pool_reward": ["pool_weighted_1", "self_choose_box_1"], "guarantee_num": 100},
                        }
                    }
                ),
                encoding="utf-8",
            )
            (tables / "test_lottery_activity_no_public.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "2": {"times": 2, "open_time": "202601250800", "free_reward": "fixed_sign_1"},
                        }
                    }
                ),
                encoding="utf-8",
            )
            (tables / "time_gift_pack.lua.json").write_text(
                json.dumps(
                    {
                        "data": {
                            "tg_1": {
                                "name": "功法消耗触发礼包",
                                "type": "inner_skill_point",
                                "add_when_cost": {"73004": 5000},
                                "show_require_charge": 198,
                                "price": 68,
                                "limit_buy": 2,
                                "reward_type": "fixed_sign_1",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            report = analyze_events(tables)
            self.assertEqual(report["summary"]["public_vs_no_public_pairs"], 1)
            by_tbl = {a["table"]: a for a in report["activities"]}

            lot = by_tbl["test_lottery_activity.lua.json"]
            self.assertEqual(lot["periods_count"], 2)
            # Single-period deterministic count must be 2, NOT 4 (never summed across periods 1 & 2!)
            self.assertEqual(lot["items"][0]["count"], 2)
            rg_modes = {rg["group_id"]: rg["reward_mode"] for rg in lot["reward_groups"]}
            self.assertEqual(rg_modes["pool_weighted_1"], "weighted_random")
            self.assertEqual(rg_modes["self_choose_box_1"], "self_choose")
            self.assertEqual(rg_modes["fixed_sign_1"], "fixed")
            self.assertTrue(lot["pity_and_expectations"])

            gift = by_tbl["time_gift_pack.lua.json"]
            self.assertEqual(gift["gift_triggers_count"], 1)
            self.assertEqual(gift["gift_triggers"][0]["add_when_cost"][0]["cumulative_cost_threshold"], 5000)
            self.assertEqual(gift["gift_triggers"][0]["show_require_charge"], 198)

            pity_rep = compute_pity_expectation(0.01, 100, mode="repeat")
            pity_first = compute_pity_expectation(0.01, 100, mode="first_only")
            self.assertTrue(pity_rep["valid"])
            self.assertLess(pity_rep["expected_draws_per_hit"], 100.0)
            self.assertAlmostEqual(pity_first["expected_hits_in_first_window"], 1.0 + (0.99**100), places=4)


if __name__ == "__main__":
    unittest.main()
