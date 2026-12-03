"""Corpus completeness diagnostics and baseline core table/module health check."""

from __future__ import annotations

from pathlib import Path

from xian_skills.lua.decrypt import normalize_logical_leaf

# Filenames that were inside base.apk on official 1.0.26081201 after a dual-source build.
# curve.lua and inner_skill_new.lua were already in the hotfix on that build, so they
# do not prove the APK was merged. daobao_basic.lua / benyuan.lua were not in that client.
APK_BASE_CANARIES: tuple[str, ...] = (
    "celebrity.lua",
    "achieve.lua",
)

# Large shards checked for presence. On official 1.0.26081201 both were inside Lua64,
# so a hit does not prove the Lua32 delta copied anything.
LUA32_ONLY_CANARIES: tuple[str, ...] = (
    "temple_refresh_new_part1.lua",
    "celebrity_levels_part1.lua",
)

# Smoke canaries for a healthy export. This list is NOT the 183 report-cited
# config tables from the original coverage audit. A passing check here does not
# mean that historical research baseline is covered.
CORE_CONFIG_TABLES: tuple[str, ...] = (
    "access.lua",
    "achieve.lua",
    "achievement.lua",
    "activity_loop.lua",
    "affix.lua",
    "affix_mark_quality_up.lua",
    "affix_mark_rank.lua",
    "affix_rank.lua",
    "all_gift_pack.lua",
    "attrib.lua",
    "beast_script_monster_attrib.lua",
    "benyuan_config.lua",
    "bit_flag.lua",
    "blood_temple_refresh.lua",
    "blood_temple_refresh_4_diy.lua",
    "calc.lua",
    "celebrity.lua",
    "celebrity_card.lua",
    "celebrity_levels_part1.lua",
    "combat_dbase.lua",
    "common_activity_exchange.lua",
    "common_activity_giftpack.lua",
    "common_activity_lottery_taichi.lua",
    "common_activity_self_plant.lua",
    "common_activity_sign.lua",
    "common_activity_throw_knife.lua",
    "curve.lua",
    "daily_gift_pack.lua",
    "daobao_line.lua",
    "daobao_pve.lua",
    "dress_new_part2.lua",
    "dress_new_part4.lua",
    "dress_new_part5.lua",
    "dynamic_gift_group.lua",
    "dynamic_gift_pack.lua",
    "gubao.lua",
    "gubao_upgrade_part3.lua",
    "helper_text.lua",
    "helper_tip.lua",
    "icon_path.lua",
    "inner_skill_bonus.lua",
    "inner_skill_levels_part1.lua",
    "inner_skill_new.lua",
    "item.lua",
    "json_manifest.lua",
    "level_job.lua",
    "lingyu.lua",
    "local_str.lua",
    "monster.lua",
    "npc.lua",
    "other_gift_pack.lua",
    "output.lua",
    "quality.lua",
    "reward_part1.lua",
    "sequence_manifest.lua",
    "shop.lua",
    "shop_name.lua",
    "skill.lua",
    "skill_addition_config.lua",
    "skill_attenuation.lua",
    "skill_bonus.lua",
    "skill_common_effect.lua",
    "skill_mod.lua",
    "skill_new.lua",
    "skill_type.lua",
    "statistic_data.lua",
    "status.lua",
    "status_new.lua",
    "std_base_level_attribs.lua",
    "std_level_config.lua",
    "std_monster_calc.lua",
    "std_standard_monster_calc.lua",
    "talisman_mold.lua",
    "talisman_mold_collect.lua",
    "talisman_mold_enhance.lua",
    "talisman_mold_legacy.lua",
    "talisman_mold_levels.lua",
    "talisman_mold_stars.lua",
    "talk_part1.lua",
    "talk_part5.lua",
    "team_temple.lua",
    "team_temple_entrance.lua",
    "team_temple_map_room.lua",
    "team_temple_map_room_batch.lua",
    "team_temple_map_room_monster.lua",
    "team_temple_map_room_piller.lua",
    "temple.lua",
    "temple_entity_camp.lua",
    "temple_mechanism.lua",
    "temple_part1.lua",
    "temple_refresh.lua",
    "temple_refresh_new.lua",
    "temple_refresh_new_part1.lua",
    "temple_refresh_new_part2.lua",
    "temple_refresh_new_part3.lua",
    "temple_refresh_new_part4.lua",
    "temple_refresh_new_part6.lua",
    "temple_refresh_status.lua",
    "temple_status_type_cfg.lua",
    "time_gift_pack.lua",
    "user_auto_basic.lua",
    "weekly_gift_pack.lua",
    "window_config.lua",
    "xianmo_battle_config.lua",
    "xianshu_rank.lua",
    "youyao_common.lua",
    "youyao_effect.lua",
    "youyao_refresh_monster.lua",
)

# 79 canonical client Lua logic modules (managers/window/messages/controls).
CORE_CODE_MODULES: tuple[str, ...] = (
    "attract_monster_mgr.lua",
    "attrib_mgr.lua",
    "battle_statistics_log_mgr.lua",
    "calc_mgr.lua",
    "charge_mgr.lua",
    "chuan_gong_mgr.lua",
    "combat_capacity_mgr.lua",
    "combat_capacity_new.lua",
    "combat_editor_mgr.lua",
    "combat_effect_arpg.lua",
    "combat_mgr.lua",
    "common_activity_taichi.lua",
    "common_activity_taichi_reward_preview.lua",
    "common_activity_taichi_reward_select.lua",
    "common_activity_throw_knife_rw_sel.lua",
    "config.lua",
    "const.lua",
    "cry.lua",
    "datatable_post_process.lua",
    "desc_mgr.lua",
    "dynamic_time_gift_mgr.lua",
    "entity_talisman.lua",
    "equip_affix_mgr.lua",
    "equip_mgr.lua",
    "fixpanel_btn_cfg.lua",
    "game_helper_for_xiange_mgr.lua",
    "inner_skill.lua",
    "inner_skill_increase_mgr.lua",
    "inner_skill_mgr.lua",
    "inner_skill_perforation_mgr.lua",
    "inner_skill_time_gift.lua",
    "lingyu_skill_desc_mgr.lua",
    "me_ent_mgr.lua",
    "me_mgr.lua",
    "mrt_temple_map.lua",
    "msg_appear.lua",
    "msg_charge_op.lua",
    "msg_chase.lua",
    "msg_login.lua",
    "msg_skill_hit.lua",
    "msg_status_update.lua",
    "msg_temple.lua",
    "nation_population.lua",
    "net_ce.lua",
    "network_mgr.lua",
    "output_mgr.lua",
    "pet_neidan_mgr.lua",
    "player_combat_controller.lua",
    "property_mgr.lua",
    "sequence_config.lua",
    "sequence_mgr.lua",
    "shop_mgr.lua",
    "skill_mgr.lua",
    "skill_mod_mgr.lua",
    "status_attract_monster.lua",
    "status_desc_mgr.lua",
    "str_mgr.lua",
    "string_ext.lua",
    "talisman_detail_preview.lua",
    "talisman_detail_view.lua",
    "talisman_mgr.lua",
    "talisman_mold_handbook.lua",
    "talisman_mold_skill_select.lua",
    "team_temple_mgr.lua",
    "temple_ef_preview.lua",
    "temple_entity_camp_mgr.lua",
    "temple_map.lua",
    "temple_mgr.lua",
    "temple_minimap.lua",
    "tips.lua",
    "tips_mgr.lua",
    "tolua.lua",
    "unlock_mgr.lua",
    "wild.lua",
    "wild_mgr.lua",
    "xian_mo_tab_attrib.lua",
    "xian_zang_lottery.lua",
    "xianmo_pvp_mgr.lua",
    "xianshu_mgr.lua",
)


def check_corpus_completeness(lua_root: Path | None, tables_root: Path | None) -> dict:
    """Verify exported config tables and decompiled code modules against canonical client baseline."""
    present_tables: set[str] = set()
    if tables_root and Path(tables_root).is_dir():
        for p in Path(tables_root).rglob("*.json"):
            if p.name.startswith("."):
                continue
            stem_raw = p.name[:-5] if p.name.endswith(".json") else p.name
            present_tables.add(normalize_logical_leaf(stem_raw).lower())

    present_code: set[str] = set()
    if lua_root and Path(lua_root).is_dir():
        for p in Path(lua_root).rglob("*.lua"):
            present_code.add(normalize_logical_leaf(p.name).lower())

    missing_apk_canaries = [t for t in APK_BASE_CANARIES if t.lower() not in present_tables]
    missing_lua32_canaries = [t for t in LUA32_ONLY_CANARIES if t.lower() not in present_tables]
    missing_core_tables = [t for t in CORE_CONFIG_TABLES if t.lower() not in present_tables]
    missing_core_code = (
        [c for c in CORE_CODE_MODULES if c.lower() not in present_code]
        if (lua_root and Path(lua_root).is_dir())
        else []
    )

    total_baseline = len(CORE_CONFIG_TABLES) + (len(CORE_CODE_MODULES) if (lua_root and Path(lua_root).is_dir()) else 0)
    missing_total = len(missing_core_tables) + len(missing_core_code)
    coverage_ratio = round((total_baseline - missing_total) / total_baseline, 6) if total_baseline else 0.0

    warnings: list[str] = []
    if missing_apk_canaries:
        warnings.append(
            f"缺失 APK 底包特征表（{', '.join(missing_apk_canaries[:5])}），说明数据源可能仅包含外部热更目录而漏提了 base.apk/assets/。"
        )
    if missing_lua32_canaries:
        warnings.append(
            f"未导出分片表（{', '.join(missing_lua32_canaries)}）。正式服 1.0.26081201 里这两张表在 Lua64 中；缺了它们只说明这几张表不在本次结果里。"
        )
    if missing_core_tables and not missing_apk_canaries and not missing_lua32_canaries:
        warnings.append(f"核心配置表存在 {len(missing_core_tables)} 项缺口：{', '.join(missing_core_tables[:8])}。")
    if missing_core_code:
        warnings.append(f"核心业务 Lua 模块存在 {len(missing_core_code)} 项缺口：{', '.join(missing_core_code[:8])}。")

    return {
        "present_table_count": len(present_tables),
        "present_code_count": len(present_code),
        "baseline_total": total_baseline,
        "baseline_table_total": len(CORE_CONFIG_TABLES),
        "baseline_code_total": len(CORE_CODE_MODULES) if (lua_root and Path(lua_root).is_dir()) else 0,
        "missing_core_tables": missing_core_tables,
        "missing_core_code": missing_core_code,
        "missing_apk_canaries": missing_apk_canaries,
        "missing_lua32_canaries": missing_lua32_canaries,
        "coverage_ratio": coverage_ratio,
        "all_core_present": missing_total == 0,
        "warnings": warnings,
    }
