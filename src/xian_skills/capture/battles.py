"""Split PVP / combat encounters in user-authorized `cap.jsonl` and extract masked attribute panels."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from xian_skills.credibility import build_credibility
from xian_skills.errors import XianError
from xian_skills.protocol.redact import mask_player_rid

CORE_COMBAT_PANEL_KEYS = (
    "hp_max",
    "mp_max",
    "hp_attack",
    "mp_attack",
    "hp_defense",
    "mp_defense",
    "hp_hitrate",
    "mp_hitrate",
    "hp_dodge",
    "mp_dodge",
    "hp_critical",
    "mp_critical",
    "hp_critical_resist",
    "mp_critical_resist",
    "hp_critical_damage",
    "mp_critical_damage",
    "hp_critical_defense",
    "mp_critical_defense",
    "hp_defense_dim",
    "mp_defense_dim",
    "hp_defense_ex",
    "mp_defense_ex",
    "endurance",
)


def _format_entity_id(rid: str, *, include_raw_ids: bool = False) -> str:
    if include_raw_ids:
        return rid
    return mask_player_rid(rid)


def extract_combat_battles(
    jsonl_path: Path,
    *,
    include_raw_ids: bool = False,
) -> dict:
    """Split a `cap.jsonl` into individual combat encounters and summarize combatant panels & damage."""
    src = Path(jsonl_path)
    if not src.is_file():
        raise XianError(f"抓包 JSONL 文件不存在：{src}")

    battles: list[dict] = []
    current: dict | None = None

    def _new_battle(start_ts: float | None, trigger: str) -> dict:
        return {
            "index": len(battles) + 1,
            "start_ts": start_ts,
            "end_ts": start_ts,
            "trigger": trigger,
            "result": None,
            "entities": {},
            "attrib_panels": defaultdict(dict),
            "damage_dealt": Counter(),
            "hits_dealt": Counter(),
            "crits_dealt": Counter(),
            "skill_usage": defaultdict(Counter),
        }

    with src.open(encoding="utf-8") as handle:
        for raw_line in handle:
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            msg = rec.get("msg")
            if not isinstance(msg, list) or not msg or not isinstance(msg[0], str):
                continue
            ts = rec.get("ts")
            ts_f = float(ts) if isinstance(ts, (int, float)) else None
            op = msg[0]
            body = msg[1] if len(msg) > 1 else None

            if op in ("show_battle_start", "enter_scene", "player_pk_start"):
                if current is not None and (current["hits_dealt"] or current["entities"]):
                    battles.append(current)
                current = _new_battle(ts_f, op)
                continue

            if current is None and op in ("appear", "attrib_update", "skill_hit", "get_player_info"):
                current = _new_battle(ts_f, op)

            if current is None:
                continue
            if ts_f is not None:
                current["end_ts"] = ts_f

            if op == "appear":
                ent = body if isinstance(body, dict) else (body[0] if isinstance(body, list) and body and isinstance(body[0], dict) else None)
                if isinstance(ent, dict) and ent.get("rid"):
                    rid = str(ent["rid"])
                    current["entities"][rid] = {
                        "entity_type": ent.get("type") or "unknown",
                        "level": ent.get("level"),
                        "hp_max": ent.get("hp_max"),
                        "mp_max": ent.get("mp_max"),
                    }
                    for pkey in CORE_COMBAT_PANEL_KEYS:
                        if isinstance(ent.get(pkey), (int, float)) and not isinstance(ent.get(pkey), bool):
                            current["attrib_panels"][rid].setdefault(pkey, ent[pkey])

            elif op == "get_player_info" and isinstance(body, list):
                for item in body:
                    if isinstance(item, dict) and item.get("rid"):
                        rid = str(item["rid"])
                        current["entities"].setdefault(rid, {"entity_type": item.get("type") or "user"})
                        for pkey in CORE_COMBAT_PANEL_KEYS:
                            if isinstance(item.get(pkey), (int, float)) and not isinstance(item.get(pkey), bool):
                                current["attrib_panels"][rid][pkey] = item[pkey]

            elif op == "attrib_update" and isinstance(body, list) and len(body) >= 2 and isinstance(body[1], list):
                rid = str(body[0] or "")
                for row in body[1]:
                    if not isinstance(row, list) or len(row) < 3:
                        continue
                    chan = row[3] if len(row) >= 4 else None
                    key, val = row[1], row[2]
                    if isinstance(key, str) and isinstance(val, (int, float)) and not isinstance(val, bool):
                        # Prefer `combat_user` total panel over sub-channels
                        if chan in (None, "combat_user") or key not in current["attrib_panels"][rid]:
                            current["attrib_panels"][rid][key] = val

            elif op == "skill_hit" and isinstance(body, list) and len(body) >= 6:
                caster = str(body[0] or "")
                skill_id = body[1]
                hp_d = int(body[4]) if isinstance(body[4], (int, float)) else 0
                mp_d = int(body[5]) if isinstance(body[5], (int, float)) else 0
                tot_d = hp_d + mp_d
                flags = body[7] if len(body) > 7 and isinstance(body[7], list) else []
                is_crit = bool(flags[0]) if flags else False
                if caster and tot_d > 0:
                    current["hits_dealt"][caster] += 1
                    current["damage_dealt"][caster] += tot_d
                    if is_crit:
                        current["crits_dealt"][caster] += 1
                    current["skill_usage"][caster][str(skill_id)] += 1

            elif op in ("show_battle_end", "battle_result"):
                current["result"] = op
                battles.append(current)
                current = None

    if current is not None and (current["hits_dealt"] or current["entities"]):
        battles.append(current)

    out_battles: list[dict] = []
    for b in battles:
        combatants: list[dict] = []
        all_rids = sorted(set(b["entities"]) | set(b["attrib_panels"]) | set(b["hits_dealt"]))
        for rid in all_rids:
            hits = b["hits_dealt"].get(rid, 0)
            crits = b["crits_dealt"].get(rid, 0)
            panel = {
                k: b["attrib_panels"][rid][k]
                for k in CORE_COMBAT_PANEL_KEYS
                if k in b["attrib_panels"].get(rid, {})
            }
            combatants.append(
                {
                    "entity_id": _format_entity_id(rid, include_raw_ids=include_raw_ids),
                    "entity_type": b["entities"].get(rid, {}).get("entity_type", "unknown"),
                    "hits_dealt": hits,
                    "crits_dealt": crits,
                    "crit_rate_observed": round(crits / hits, 4) if hits > 0 else None,
                    "total_damage_dealt": b["damage_dealt"].get(rid, 0),
                    "top_skills": b["skill_usage"][rid].most_common(10),
                    "panel": panel,
                }
            )
        dur = (
            round(b["end_ts"] - b["start_ts"], 2)
            if isinstance(b["start_ts"], float) and isinstance(b["end_ts"], float)
            else None
        )
        out_battles.append(
            {
                "battle_index": b["index"],
                "trigger": b["trigger"],
                "duration_seconds": dur,
                "combatant_count": len(combatants),
                "combatants": combatants,
            }
        )

    return {
        "battle_count": len(out_battles),
        "ids_masked": not include_raw_ids,
        "battles": out_battles,
        "credibility": build_credibility(
            data_completeness="complete" if out_battles else "partial",
            verified_facts=["战斗场次切分、各实体命中伤害汇总与 combat_user 面板快照均直接提取自本地会话帧。"],
            unverified_boundaries=[
                "仅下发了协议帧出现过的属性键（若某隐藏词条未随 get_player_info / attrib_update 同步，则面板快照中不会出现）。"
            ],
        ),
    }
