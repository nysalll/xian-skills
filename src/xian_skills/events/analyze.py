"""Structured analysis of event, lottery, reward-group, and triggered gift-pack tables.

Replaces naive full-table summation with semantically faithful mechanics extraction:
1. Foreign-key `reward` / `reward_part*` + `item` / `item_part*` loading and cycle-safe recursive expansion.
2. Period / loop / schedule partitioning (`open_time`, `times`, `loop_id`) — never sums multi-year history together.
3. Public vs `*_no_public` (Zhengdao/preview) schedule visibility distinction and side-by-side pairing.
4. Reward group classification: `fixed` (deterministic), `weighted_random` (normalized probabilities + expectation),
   `self_choose` (mutually exclusive options), and `level_banded` (realm/level intervals).
5. Pity / guarantee (`guarantee`, `pity`, `is_big_reward`) mathematical expectation (`repeat`, `first_only`, `tower_layer`).
6. Triggered & dynamic gift packs (`time_gift_pack` `add_when_cost` / `show_require_charge`, `dynamic_gift_pack`).
7. Explicit `parse_status` (`parsed` / `partial` / `unparsed`) with raw evidence snippets instead of misleading zeros.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.lua.decrypt import normalize_logical_leaf

HINTS = (
    "activity",
    "event",
    "huodong",
    "gift",
    "reward",
    "shop",
    "exchange",
    "mission",
    "task",
    "sign",
    "lottery",
    "pool",
    "turn",
    "festival",
    "xian_zang",
    "xianzang",
    "yuandan",
    "chunjie",
    "anniversary",
    "pass",
    "zhanling",
)

REWARD_FIELD_KEYS = frozenset(
    {
        "reward",
        "rewards",
        "reward_type",
        "reward_id",
        "reward_ids",
        "award",
        "awards",
        "gain",
        "bonus",
        "drop",
        "active_reward",
        "line_reward",
        "big_reward",
        "must_reward",
        "free_reward",
        "extra_reward",
        "finish_reward",
    }
)
COST_FIELD_KEYS = frozenset(
    {
        "cost",
        "costs",
        "price",
        "consume",
        "need",
        "exchange_cost",
        "need_cost",
        "buy_cost",
        "unlock_cost",
        "ticket",
    }
)
COUNT_KEYS = ("count", "num", "amount", "value", "qty")
ID_KEYS = ("id", "item_id", "class_id", "item", "cfg_id")
PERIOD_KEYS = ("open_time", "start_time", "begin_time", "times", "loop_id", "period", "season", "round", "activity_id")
TIME_KEYS = ("preview_time", "open_time", "start_time", "begin_time", "end_time", "close_time", "reward_unlock_time")
PITY_KEYS = ("guarantee", "guarantee_num", "guarantee_count", "guarantee_slot", "pity", "baodi", "must_hit", "big_reward_guarantee")

_SKIP_JSON = {"catalog.json", "master_index.json", "function_index.json", "constants_index.json", "build_report.json"}
_RE_COMPACT_TIME = re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})?$")


def _load_payload(path: Path) -> tuple[object, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "data" in raw and isinstance(raw["data"], (dict, list)):
        return raw["data"], raw
    return raw, {}


def format_compact_time(val: object) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    m = _RE_COMPACT_TIME.match(s)
    if m:
        sec = f":{m.group(6)}" if m.group(6) else ""
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}{sec}"
    return s if len(s) >= 8 else None


def compute_pity_expectation(base_prob: float, pity_at: int, mode: str = "repeat") -> dict:
    """Exact mathematical expectation for pity/guarantee lottery mechanics."""
    if pity_at <= 0 or base_prob < 0 or base_prob > 1:
        return {"valid": False}
    if base_prob >= 1.0:
        return {"valid": True, "mode": mode, "base_prob": 1.0, "pity_at": pity_at, "expected_draws_per_hit": 1.0, "effective_rate": 1.0}

    if mode == "repeat":
        if base_prob == 0.0:
            exp_draws = float(pity_at)
        else:
            exp_draws = (1.0 - (1.0 - base_prob) ** pity_at) / base_prob
        return {
            "valid": True,
            "mode": "repeat",
            "quantity": "expected_draws_until_hit",
            "formula": "(1 - (1-p)^M) / p",
            "scope": "truncated_geometric_model",
            "not_a_proven_server_rule": True,
            "base_prob": round(base_prob, 6),
            "pity_at": pity_at,
            "expected_draws_per_hit": round(exp_draws, 4),
            "effective_rate": round(1.0 / exp_draws, 6),
            "prob_reach_hard_pity": round((1.0 - base_prob) ** (pity_at - 1), 6),
            "note": "这是截断几何分布下的期望抽数。只有活动脚本写明保底按这个规则重置时才能当作该活动的抽数。",
        }

    if mode == "first_only":
        # First `pity_at` draws guarantee >=1 hit (`E[hits in M] = M*p + (1-p)^M`), subsequent draws revert to `base_prob`
        expected_hits_in_window = pity_at * base_prob + (1.0 - base_prob) ** pity_at
        return {
            "valid": True,
            "mode": "first_only",
            "quantity": "expected_hit_count_in_window",
            "formula": "M*p + (1-p)^M",
            "scope": "window_hit_count_model",
            "not_a_proven_server_rule": True,
            "base_prob": round(base_prob, 6),
            "pity_at": pity_at,
            "expected_hits_in_first_window": round(expected_hits_in_window, 4),
            "post_window_rate": round(base_prob, 6),
            "prob_rely_on_guarantee": round((1.0 - base_prob) ** (pity_at - 1), 6),
            "note": "这是窗口内的期望命中件数，不是期望抽数。不要把它写成保底抽数。",
        }

    return {"valid": False, "mode": mode}


def _load_reference_maps(tables: Path) -> tuple[dict[str, str], dict[str, object]]:
    """Load merged `item` names (`{id_str: name}`) and merged `reward` + `reward_part*` groups (`{group_key: entries}`)."""
    item_names: dict[str, str] = {}
    reward_groups: dict[str, object] = {}

    for path in sorted(tables.rglob("*.json")):
        if path.name.startswith(".") or path.name.startswith("_") or path.name in _SKIP_JSON:
            continue
        logical = normalize_logical_leaf(path.name[:-5] if path.name.endswith(".json") else path.name).lower()
        is_reward_tbl = logical == "reward.lua" or logical.startswith("reward_part")
        is_item_tbl = logical == "item.lua" or logical.startswith("item_part")
        try:
            data, _meta = _load_payload(path)
        except (OSError, json.JSONDecodeError):
            continue

        if is_reward_tbl and isinstance(data, dict):
            for k, v in data.items():
                reward_groups[str(k)] = v

        if isinstance(data, dict):
            rows_iter = data.items()
        elif isinstance(data, list):
            rows_iter = [(str(idx), row) for idx, row in enumerate(data)]
        else:
            continue

        for rk, row in rows_iter:
            if not isinstance(row, dict) or "name" not in row:
                continue
            nm = row.get("name")
            if not isinstance(nm, str) or not nm.strip():
                continue
            if is_item_tbl:
                cid = row.get("class_id", row.get("id", rk))
                item_names[str(cid)] = nm
            else:
                for ik in ID_KEYS:
                    if ik in row and str(row[ik]) not in item_names:
                        item_names[str(row[ik])] = nm
                        break
    return item_names, reward_groups


def _extract_reward_entry(entry: dict, item_names: dict[str, str]) -> dict | None:
    data = entry.get("data")
    cid = None
    amt = entry.get("amount", entry.get("count", entry.get("num")))
    if isinstance(data, dict):
        cid = data.get("class_id", data.get("id", data.get("item_id")))
        if amt is None:
            amt = data.get("amount", data.get("count", 1))
    elif data is not None and not isinstance(data, (list, bool)):
        cid = data
    else:
        for ik in ID_KEYS:
            if ik in entry:
                cid = entry[ik]
                break
    if cid is None:
        return None
    if amt is None:
        amt = 1
    try:
        num_amt = float(amt)
        if num_amt.is_integer():
            num_amt = int(num_amt)
    except (TypeError, ValueError):
        return None

    weight = entry.get("weight", entry.get("prob", entry.get("probability", entry.get("rate"))))
    num_weight = None
    if isinstance(weight, (int, float)) and not isinstance(weight, bool):
        num_weight = float(weight)

    out: dict = {
        "id": cid,
        "name": entry.get("desc") or item_names.get(str(cid)),
        "count": num_amt,
    }
    if num_weight is not None:
        out["weight"] = num_weight
    if entry.get("is_big_reward"):
        out["is_big_reward"] = True
    if "level_min" in entry or "level_max" in entry:
        out["level_band"] = [entry.get("level_min"), entry.get("level_max")]
    return out


def resolve_reward_group(
    group_key: str,
    reward_groups: dict[str, object],
    item_names: dict[str, str],
    *,
    parent_hint: str = "",
    visited: set[str] | None = None,
    depth: int = 0,
) -> dict | None:
    """Resolve and classify a foreign-key `reward` group (`fixed`, `weighted_random`, `self_choose`, `level_banded`)."""
    if depth > 4:
        return None
    visited = set(visited or set())
    if group_key in visited:
        return {"group_id": group_key, "reward_mode": "cycle_detected", "entries": []}
    visited.add(group_key)

    raw = reward_groups.get(group_key)
    if raw is None:
        return None

    entries_raw: list[dict] = []
    if isinstance(raw, list):
        entries_raw = [e for e in raw if isinstance(e, dict)]
    elif isinstance(raw, dict):
        if "data" in raw or "class_id" in raw or "id" in raw:
            entries_raw = [raw]
        else:
            for band_k, sub in raw.items():
                if isinstance(sub, list):
                    for item in sub:
                        if isinstance(item, dict):
                            entries_raw.append({"level_min": band_k, **item})
                elif isinstance(sub, dict):
                    entries_raw.append(sub)

    parsed_entries = []
    nested_groups = []
    for e in entries_raw:
        item_rec = _extract_reward_entry(e, item_names)
        if item_rec is not None:
            sub_rk = str(item_rec["id"])
            if sub_rk in reward_groups and sub_rk not in visited:
                sub_res = resolve_reward_group(sub_rk, reward_groups, item_names, visited=visited, depth=depth + 1)
                if sub_res:
                    nested_groups.append(sub_res)
            parsed_entries.append(item_rec)

    hint_lower = f"{group_key} {parent_hint}".lower()
    has_choose = any(tok in hint_lower for tok in ("self_choose", "choose", "select", "optional"))
    weights = [e["weight"] for e in parsed_entries if "weight" in e and e["weight"] > 0]
    level_bands = {tuple(e["level_band"]) for e in parsed_entries if "level_band" in e}

    if has_choose and len(parsed_entries) > 1:
        mode = "self_choose"
    elif weights and len(parsed_entries) > 1:
        mode = "weighted_random"
    elif len(level_bands) > 1:
        mode = "level_banded"
    else:
        mode = "fixed"

    result: dict = {
        "group_id": group_key,
        "reward_mode": mode,
        "entries_count": len(parsed_entries),
        "entries": parsed_entries[:30],
    }

    if mode == "weighted_random":
        total_w = sum(e.get("weight", 0.0) for e in parsed_entries)
        expected_per_draw = []
        big_prob = 0.0
        if total_w > 0:
            for e in parsed_entries:
                p = e.get("weight", 0.0) / total_w
                if e.get("is_big_reward"):
                    big_prob += p
                expected_per_draw.append(
                    {
                        "id": e["id"],
                        "name": e.get("name"),
                        "count": e["count"],
                        "prob": round(p, 6),
                        "expected_amount": round(p * float(e["count"]), 6),
                        **({"is_big_reward": True} if e.get("is_big_reward") else {}),
                    }
                )
        result["total_weight"] = total_w
        result["expected_per_draw"] = expected_per_draw[:30]
        if big_prob > 0:
            result["big_reward_prob"] = round(big_prob, 6)
    elif mode == "self_choose":
        result["choose_count"] = 1
        result["note"] = "自选互斥奖励组：单次开启仅可从中任选指定项，不可将全部候选项相加。"
    elif mode == "level_banded":
        result["bands_count"] = len(level_bands)
        result["note"] = "按角色境界/等级区间互斥下发，不可跨等级段累加。"

    if nested_groups:
        result["nested_groups"] = nested_groups
    return result


def _parse_inline_item(value: object, item_names: dict[str, str], reward_groups: dict[str, object]) -> dict | None:
    """Safely parse inline item/cost specifications without miscounting string foreign keys."""
    if isinstance(value, dict):
        # Price dict like `{"gold": 500}` or `{"rmb": 68}`
        if set(value.keys()) <= {"gold", "rmb", "diamond", "coin", "silver"} and len(value) == 1:
            curr, amt = next(iter(value.items()))
            if isinstance(amt, (int, float)) and not isinstance(amt, bool):
                return {"id": curr, "name": {"gold": "机缘", "rmb": "人民币(元)"}.get(curr, curr), "count": amt}
        item_id = next((value.get(key) for key in ID_KEYS if key in value), None)
        count = next((value.get(key) for key in COUNT_KEYS if key in value), None)
        if item_id is not None and isinstance(count, (int, float)) and not isinstance(count, bool):
            weight = value.get("weight", value.get("prob", value.get("probability")))
            rec = {"id": item_id, "name": item_names.get(str(item_id)), "count": count}
            if isinstance(weight, (int, float)) and not isinstance(weight, bool) and weight > 0:
                rec["weight"] = float(weight)
            return rec
        return None

    if isinstance(value, list) and len(value) in (2, 3) and all(not isinstance(x, (dict, list)) for x in value):
        a, b = value[0], value[1]
        # Never treat `[unlock_stage, "foreign_reward_key"]` or `["rk1", "rk2"]` as inline `(id, count)`!
        if isinstance(a, str) and a in reward_groups:
            return None
        if isinstance(b, str) and b in reward_groups:
            return None
        if isinstance(a, (int, str)) and not isinstance(a, bool) and isinstance(b, (int, float)) and not isinstance(b, bool):
            # Guard against `[1, 2, 3]` plain id arrays when len == 3 unless `len == 2`
            if len(value) == 2:
                return {"id": a, "name": item_names.get(str(a)), "count": b}
            if len(value) == 3 and isinstance(value[2], (int, float)):
                # `[item_id, count, weight]`
                return {"id": a, "name": item_names.get(str(a)), "count": b, "weight": float(value[2])}
    return None


def _detect_period_key(row: dict) -> str:
    for pk in PERIOD_KEYS:
        val = row.get(pk)
        if val is not None and not isinstance(val, (dict, list)) and str(val).strip() != "":
            t_fmt = format_compact_time(val) if "time" in pk else None
            return f"{pk}={t_fmt or val}"
    return "default"


def _extract_schedule_window(data: object) -> list[dict]:
    windows = []
    rows = data.values() if isinstance(data, dict) else (data if isinstance(data, list) else [])
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        win = {}
        for tk in TIME_KEYS:
            if tk in row and row[tk] is not None and not isinstance(row[tk], (dict, list)):
                win[tk] = format_compact_time(row[tk]) or str(row[tk])
        if win:
            sig = json.dumps(win, sort_keys=True, ensure_ascii=False)
            if sig not in seen:
                seen.add(sig)
                windows.append(win)
        if len(windows) >= 12:
            break
    return windows


def _extract_gift_triggers_from_table(
    logical_name: str,
    data: object,
    item_names: dict[str, str],
    reward_groups: dict[str, object],
) -> list[dict]:
    if not isinstance(data, dict):
        return []
    is_gift_table = any(tok in logical_name for tok in ("time_gift_pack", "dynamic_gift_pack", "all_gift_pack", "gift_pack"))
    triggers = []
    for pack_id, row in data.items():
        if not isinstance(row, dict):
            continue
        awc = row.get("add_when_cost")
        req_charge = row.get("show_require_charge", row.get("require_charge"))
        pack_type = row.get("type")
        has_trigger_fields = bool(awc or req_charge is not None or "dy_" in str(pack_id) or (is_gift_table and pack_type))
        if not has_trigger_fields:
            continue

        cost_triggers = []
        if isinstance(awc, dict):
            for cid, threshold in awc.items():
                cost_triggers.append(
                    {
                        "item_id": cid,
                        "item_name": item_names.get(str(cid)),
                        "cumulative_cost_threshold": threshold,
                    }
                )

        price_raw = row.get("price", row.get("rmb", row.get("cost")))
        price_parsed = _parse_inline_item(price_raw, item_names, reward_groups) if isinstance(price_raw, (dict, list)) else price_raw

        rt = row.get("reward_type", row.get("reward"))
        rt_keys = rt if isinstance(rt, list) else ([rt] if rt is not None else [])
        resolved_rgs = []
        for rk in rt_keys[:4]:
            if isinstance(rk, (str, int)) and str(rk) in reward_groups:
                rg = resolve_reward_group(str(rk), reward_groups, item_names)
                if rg:
                    resolved_rgs.append(rg)

        dbase = row.get("dbase") if isinstance(row.get("dbase"), dict) else {}
        triggers.append(
            {
                "pack_id": str(pack_id),
                "name": row.get("name") or row.get("desc"),
                "trigger_type": pack_type or ("dynamic_cycle" if "dynamic" in logical_name else "direct"),
                "add_when_cost": cost_triggers,
                "show_require_charge": req_charge,
                "skill_id": row.get("skill_id"),
                "level_limit": row.get("level", row.get("level_limit")),
                "show_special": dbase.get("show_special"),
                "price": price_parsed,
                "buy_limit": row.get("limit_buy", row.get("buy_limit", row.get("count_limit"))),
                "duration_sec": row.get("last_time", row.get("duration")),
                "rewards": resolved_rgs,
            }
        )
    return triggers


def _score_table(rel: str, field_names: list[str]) -> int:
    logical = normalize_logical_leaf(rel[:-5] if rel.endswith(".json") else rel).lower()
    # Skip standalone base `reward_part*` and `item_part*` catalogs as "events" (they are foreign-key dictionaries!)
    if logical == "reward.lua" or logical.startswith("reward_part") or logical == "item.lua" or logical.startswith("item_part"):
        return 0
    text = logical + " " + " ".join(field_names).lower()
    return sum(1 for hint in HINTS if hint in text)


def _analyze_single_table(
    rel: str,
    data: object,
    item_names: dict[str, str],
    reward_groups: dict[str, object],
) -> dict | None:
    if isinstance(data, dict):
        records = [(str(k), v) for k, v in data.items()]
    elif isinstance(data, list):
        records = [(str(i), v) for i, v in enumerate(data)]
    else:
        return None

    field_seen: dict[str, None] = {}
    for _k, row in records[:500]:
        if isinstance(row, dict):
            for fk in row.keys():
                field_seen.setdefault(str(fk), None)
    fields = list(field_seen.keys())
    score = _score_table(rel, fields)
    if score <= 0:
        return None

    logical = normalize_logical_leaf(rel[:-5] if rel.endswith(".json") else rel)
    stem_no_lua = logical[:-4] if logical.endswith(".lua") else logical
    schedule_visibility = "zhengdao_no_public" if "_no_public" in stem_no_lua.lower() else "public"

    periods_deterministic: dict[str, dict[str, dict]] = defaultdict(dict)
    resolved_groups: dict[str, dict] = {}
    inline_weighted_pools: list[dict] = []
    pity_rules: list[dict] = []
    unparsed_evidence: list[dict] = []

    def _add_det_item(period_id: str, kind: str, item_rec: dict) -> None:
        try:
            amt = float(item_rec["count"])
        except (TypeError, ValueError):
            return
        slot_key = f"{kind}:{item_rec['id']}"
        slot = periods_deterministic[period_id].setdefault(
            slot_key,
            {
                "kind": kind,
                "id": item_rec["id"],
                "count": 0.0,
                "name": item_rec.get("name") or item_names.get(str(item_rec["id"])),
            },
        )
        slot["count"] += amt
        if slot["count"].is_integer():
            slot["count"] = int(slot["count"])

    def _inspect_field(period_id: str, rec_id: str, fkey: str, val: object, depth: int = 0) -> None:
        if depth > 6 or val is None or val == "" or val == [] or val == {}:
            return
        fl = fkey.lower()
        is_reward = fl in REWARD_FIELD_KEYS or fl.endswith(("_reward", "_rewards", "_award", "_awards"))
        is_cost = fl in COST_FIELD_KEYS or fl.endswith(("_cost", "_costs", "_price", "_consume"))

        if fl in PITY_KEYS and isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
            pity_rules.append({"record_id": rec_id, "period": period_id, "field": fkey, "value": int(val)})
            return

        if not (is_reward or is_cost):
            if isinstance(val, dict):
                for sk, sv in val.items():
                    _inspect_field(period_id, rec_id, str(sk), sv, depth + 1)
            elif isinstance(val, list):
                for item in val[:100]:
                    if isinstance(item, dict):
                        for sk, sv in item.items():
                            _inspect_field(period_id, rec_id, str(sk), sv, depth + 1)
            return

        kind = "reward" if is_reward else "cost"

        # 1. Foreign-key string/int into `reward_groups`
        if is_reward and isinstance(val, (str, int)) and not isinstance(val, bool) and str(val) in reward_groups:
            rk = str(val)
            rg = resolved_groups.get(rk) or resolve_reward_group(rk, reward_groups, item_names, parent_hint=fkey)
            if rg:
                resolved_groups[rk] = rg
                if rg["reward_mode"] == "fixed":
                    for e in rg["entries"]:
                        _add_det_item(period_id, "reward", e)
                return

        # 2. Single inline item / price
        inline_single = _parse_inline_item(val, item_names, reward_groups)
        if inline_single is not None:
            if "weight" in inline_single and kind == "reward":
                inline_weighted_pools.append({"record_id": rec_id, "field": fkey, "entries": [inline_single]})
            else:
                _add_det_item(period_id, kind, inline_single)
            return

        # 3. Scalar price (e.g. `price = 68` RMB or `ticket = 1`)
        if is_cost and isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
            curr_id = "rmb" if fl == "price" else fkey
            curr_nm = "人民币(元)" if fl == "price" else fkey
            _add_det_item(period_id, "cost", {"id": curr_id, "name": curr_nm, "count": val})
            return

        # 4. List of foreign keys, `[unlock_stage, reward_key]` pairs, or inline items
        if isinstance(val, list):
            parsed_in_list = []
            resolved_any_fk = False
            for elem in val:
                if is_reward and isinstance(elem, (str, int)) and not isinstance(elem, bool) and str(elem) in reward_groups:
                    rk = str(elem)
                    rg = resolved_groups.get(rk) or resolve_reward_group(rk, reward_groups, item_names, parent_hint=fkey)
                    if rg:
                        resolved_groups[rk] = rg
                        resolved_any_fk = True
                        if rg["reward_mode"] == "fixed":
                            for e in rg["entries"]:
                                _add_det_item(period_id, "reward", e)
                    continue
                if (
                    is_reward
                    and isinstance(elem, list)
                    and len(elem) == 2
                    and isinstance(elem[0], int)
                    and isinstance(elem[1], (str, int))
                    and str(elem[1]) in reward_groups
                ):
                    rk = str(elem[1])
                    rg = resolved_groups.get(rk) or resolve_reward_group(rk, reward_groups, item_names, parent_hint=fkey)
                    if rg:
                        resolved_groups[rk] = rg
                        resolved_any_fk = True
                    continue
                sub_inline = _parse_inline_item(elem, item_names, reward_groups)
                if sub_inline is not None:
                    parsed_in_list.append(sub_inline)
                elif isinstance(elem, (list, dict)):
                    _inspect_field(period_id, rec_id, fkey, elem, depth + 1)

            if parsed_in_list:
                has_w = any("weight" in x for x in parsed_in_list) and len(parsed_in_list) > 1
                if has_w and kind == "reward":
                    tot_w = sum(x.get("weight", 0.0) for x in parsed_in_list)
                    inline_weighted_pools.append(
                        {
                            "record_id": rec_id,
                            "period": period_id,
                            "field": fkey,
                            "total_weight": tot_w,
                            "entries": [
                                {
                                    **x,
                                    "prob": round(x.get("weight", 0.0) / tot_w, 6) if tot_w > 0 else None,
                                    "expected_amount": round((x.get("weight", 0.0) / tot_w) * float(x["count"]), 6) if tot_w > 0 else None,
                                }
                                for x in parsed_in_list
                            ],
                        }
                    )
                else:
                    for x in parsed_in_list:
                        _add_det_item(period_id, kind, x)
                return
            if resolved_any_fk:
                return

        # 5. Dict mapping tier/slot -> foreign key or item
        if isinstance(val, dict):
            before_det = sum(len(v) for v in periods_deterministic.values())
            before_rg = len(resolved_groups)
            for sk, sv in val.items():
                _inspect_field(period_id, rec_id, fkey, sv, depth + 1)
            if sum(len(v) for v in periods_deterministic.values()) > before_det or len(resolved_groups) > before_rg:
                return

        # 6. Unrecognized structure on a reward/cost field -> record explicit `unparsed` evidence!
        if len(unparsed_evidence) < 12:
            raw_preview = json.dumps(val, ensure_ascii=False)
            if len(raw_preview) > 160:
                raw_preview = raw_preview[:157] + "..."
            unparsed_evidence.append({"record_id": rec_id, "field": fkey, "kind": kind, "raw_sample": raw_preview})

    for rec_id, row in records:
        if isinstance(row, dict):
            p_id = _detect_period_key(row)
            for fk, fv in row.items():
                _inspect_field(p_id, rec_id, str(fk), fv, 0)

    gift_triggers = _extract_gift_triggers_from_table(logical.lower(), data, item_names, reward_groups)
    schedules = _extract_schedule_window(data)

    # Couple pity rules with weighted pools if both exist in this table
    lottery_expectations = []
    if pity_rules:
        weighted_rgs = [rg for rg in resolved_groups.values() if rg["reward_mode"] == "weighted_random"]
        for pr in pity_rules[:8]:
            pity_n = pr["value"]
            big_p = next((rg.get("big_reward_prob") for rg in weighted_rgs if rg.get("big_reward_prob")), None)
            exp_repeat = compute_pity_expectation(big_p, pity_n, mode="repeat") if big_p else None
            exp_first = compute_pity_expectation(big_p, pity_n, mode="first_only") if big_p else None
            lottery_expectations.append(
                {
                    **pr,
                    "big_reward_base_prob": big_p,
                    "expectation_if_repeat_pity": exp_repeat,
                    "expectation_if_first_window_only": exp_first,
                }
            )

    periods_out = {pid: list(items_map.values()) for pid, items_map in periods_deterministic.items()}
    # Representative single-period `items` (latest/last period, NEVER summing multi-period history together!)
    if len(periods_out) == 1:
        rep_period_key = next(iter(periods_out.keys()))
        rep_items = periods_out[rep_period_key]
    elif periods_out:
        rep_period_key = sorted(periods_out.keys())[-1]
        rep_items = periods_out[rep_period_key]
    else:
        rep_period_key = None
        rep_items = []

    has_structured = bool(rep_items or resolved_groups or inline_weighted_pools or gift_triggers or schedules)
    if has_structured and not unparsed_evidence:
        parse_status = "parsed"
    elif has_structured and unparsed_evidence:
        parse_status = "partial"
    else:
        parse_status = "unparsed"

    return {
        "table": rel,
        "logical_table": logical,
        "score": score,
        "entries": len(records),
        "parse_status": parse_status,
        "schedule_visibility": schedule_visibility,
        "schedule_windows": schedules,
        "fields": fields[:40],
        "periods_count": len(periods_out),
        "representative_period": rep_period_key,
        "items": rep_items,
        "periods": periods_out,
        "reward_groups": list(resolved_groups.values())[:40],
        "inline_weighted_pools": inline_weighted_pools[:20],
        "pity_and_expectations": lottery_expectations,
        "gift_triggers_count": len(gift_triggers),
        "gift_triggers": gift_triggers[:40],
        "unparsed_evidence": unparsed_evidence,
    }


def _pair_public_and_no_public(activities: list[dict]) -> list[dict]:
    by_stem: dict[str, dict[str, dict]] = defaultdict(dict)
    for act in activities:
        logical = act.get("logical_table") or ""
        stem = logical[:-4] if logical.endswith(".lua") else logical
        if stem.lower().endswith("_no_public"):
            base = stem[:-10]
            by_stem[base.lower()]["no_public"] = act
        else:
            by_stem[stem.lower()]["public"] = act

    pairs = []
    for base, pair in sorted(by_stem.items()):
        if "public" in pair and "no_public" in pair:
            pub = pair["public"]
            npub = pair["no_public"]
            pairs.append(
                {
                    "activity_stem": base,
                    "public_table": pub["table"],
                    "no_public_table": npub["table"],
                    "public_entries": pub["entries"],
                    "no_public_entries": npub["entries"],
                    "public_schedule": pub.get("schedule_windows") or [],
                    "no_public_schedule": npub.get("schedule_windows") or [],
                }
            )
    return pairs


def analyze(
    tables: Path,
    other: Path | None = None,
    *,
    table_filter: str | None = None,
    limit: int = 0,
) -> dict:
    tables = Path(tables)
    if not tables.is_dir():
        raise XianError(f"配置目录不存在：{tables}")

    item_names, reward_groups = _load_reference_maps(tables)
    rx = re.compile(table_filter, re.I) if table_filter else None

    activities = []
    for path in sorted(tables.rglob("*.json")):
        if path.name.startswith(".") or path.name.startswith("_") or path.name in _SKIP_JSON:
            continue
        rel = path.relative_to(tables).as_posix()
        if rx and not rx.search(rel):
            continue
        try:
            data, _meta = _load_payload(path)
        except (OSError, json.JSONDecodeError):
            continue
        analyzed = _analyze_single_table(rel, data, item_names, reward_groups)
        if analyzed is not None:
            activities.append(analyzed)

    activities.sort(key=lambda row: (-row["score"], row["table"]))
    schedule_pairs = _pair_public_and_no_public(activities)
    if limit and limit > 0:
        activities = activities[:limit]

    status_counts = {"parsed": 0, "partial": 0, "unparsed": 0}
    for act in activities:
        st = act.get("parse_status", "unparsed")
        status_counts[st] = status_counts.get(st, 0) + 1

    report: dict = {
        "summary": {
            "activities_found": len(activities),
            "reference_items_loaded": len(item_names),
            "reference_reward_groups_loaded": len(reward_groups),
            "public_vs_no_public_pairs": len(schedule_pairs),
            "parse_status_counts": status_counts,
        },
        "schedule_pairs": schedule_pairs,
        "activities": activities,
        "assumptions": [
            "按活动期次/轮次 (open_time/times/loop_id) 隔离统计，绝不将跨期历史配置表记录盲目相加；items 字段仅展示代表单期的确定性配置项。",
            "外键奖励组已联动 reward / reward_part* 展开并自动区分为固定必得 (fixed)、权重随机池 (weighted_random)、自选互斥 (self_choose) 与等级分段 (level_banded)。",
            "权重随机池仅输出归一化概率与单抽数学期望，自选箱标注互斥选项，均不混入确定性直给总额。",
            "保底模型同时给出每轮循环硬保底 (repeat) 与仅首轮窗口保底 (first_only) 两种常见客户端规则的数学期望；具体采用哪一种需结合对应活动窗口 Lua 脚本或服务器规则说明确认。",
            "未识别的复杂嵌套字段均显式标记为 partial/unparsed 并保留原始样本证据，不以 0 伪装完整解析。",
        ],
        "evidence": "client_tables",
    }
    if other and Path(other).is_dir():
        report["channel_diff"] = _diff_dirs(tables, Path(other))
    return report


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _diff_dirs(left: Path, right: Path) -> dict:
    left_files = {
        normalize_logical_leaf(p.name[:-5] if p.name.endswith(".json") else p.name): p
        for p in left.rglob("*.json")
        if not p.name.startswith(".") and p.name not in _SKIP_JSON
    }
    right_files = {
        normalize_logical_leaf(p.name[:-5] if p.name.endswith(".json") else p.name): p
        for p in right.rglob("*.json")
        if not p.name.startswith(".") and p.name not in _SKIP_JSON
    }
    added = sorted(set(right_files) - set(left_files))
    removed = sorted(set(left_files) - set(right_files))
    changed = sorted(
        k for k in set(left_files) & set(right_files) if _digest(left_files[k]) != _digest(right_files[k])
    )
    return {"added": added, "removed": removed, "changed": changed}


def to_markdown(report: dict) -> str:
    summ = report.get("summary") or {}
    lines = [
        "# 活动与礼包配置结构化分析报告",
        "",
        f"- 证据级别：`{report.get('evidence', 'client_tables')}` | 活动相关表：`{summ.get('activities_found', 0)}` 张 | 已加载道具字典：`{summ.get('reference_items_loaded', 0)}` 条 | 已加载外键奖励组：`{summ.get('reference_reward_groups_loaded', 0)}` 组",
        f"- 解析状态分布：`{summ.get('parse_status_counts', {})}`",
        "",
    ]

    pairs = report.get("schedule_pairs") or []
    if pairs:
        lines.extend(["## 公开排期表与证道 (`*_no_public`) 对照", ""])
        for p in pairs[:20]:
            lines.append(
                f"- **`{p['activity_stem']}`**：公开表 `{p['public_table']}` ({p['public_entries']} 条, 窗口 {p['public_schedule'][:2]}) vs 证道表 `{p['no_public_table']}` ({p['no_public_entries']} 条, 窗口 {p['no_public_schedule'][:2]})"
            )
        lines.append("")

    for row in report.get("activities") or []:
        lines.append(
            f"## `{row['table']}` (`status={row.get('parse_status')}`, `visibility={row.get('schedule_visibility')}`, 期次数={row.get('periods_count', 0)})"
        )
        lines.append("")
        if row.get("schedule_windows"):
            lines.append(f"- 时间窗口（示例）：`{json.dumps(row['schedule_windows'][:3], ensure_ascii=False)}`")
        if row.get("items"):
            lines.append(f"- 代表期次 (`{row.get('representative_period')}`) 确定性配置项：")
            for item in row["items"][:25]:
                label = item.get("name") or item["id"]
                lines.append(f"  - [{item['kind']}] {label} (`{item['id']}`)：{item['count']}")
        if row.get("reward_groups"):
            lines.append(f"- 外键奖励组（共 {len(row['reward_groups'])} 组，分类展示前 8 组）：")
            for rg in row["reward_groups"][:8]:
                lines.append(f"  - `{rg['group_id']}` -> 模式=`{rg['reward_mode']}` (条目数={rg['entries_count']})")
                if rg["reward_mode"] == "weighted_random":
                    for exp in (rg.get("expected_per_draw") or [])[:5]:
                        nm = exp.get("name") or exp["id"]
                        lines.append(f"    - 概率项: {nm}×{exp['count']} | 概率={exp['prob'] * 100:.2f}% | 单抽期望={exp['expected_amount']}")
                elif rg["reward_mode"] == "self_choose":
                    opts = " / ".join(f"{e.get('name') or e['id']}×{e['count']}" for e in rg["entries"][:6])
                    lines.append(f"    - 自选候选项（互斥，任选 {rg.get('choose_count', 1)}）: {opts}")
        if row.get("pity_and_expectations"):
            lines.append("- 保底字段与期望测算：")
            for pe in row["pity_and_expectations"]:
                lines.append(f"  - 记录 `{pe['record_id']}` 字段 `{pe['field']}={pe['value']}` (大奖基础率={pe.get('big_reward_base_prob')})")
        if row.get("gift_triggers_count", 0) > 0:
            lines.append(f"- 触发/限时礼包条目：共 `{row['gift_triggers_count']}` 条（含消耗阈值 `add_when_cost` 或累充门槛 `show_require_charge`）")
            for gt in (row.get("gift_triggers") or [])[:5]:
                lines.append(
                    f"  - 礼包 `{gt['pack_id']}` ({gt.get('name') or ''}): type=`{gt['trigger_type']}`, price=`{gt.get('price')}`, 限购=`{gt.get('buy_limit')}`, add_when_cost=`{gt.get('add_when_cost')}`, require_charge=`{gt.get('show_require_charge')}`"
                )
        if row.get("unparsed_evidence"):
            lines.append(f"- **未完全解析字段 (`unparsed_evidence`)**：共 {len(row['unparsed_evidence'])} 处需结合对应 Lua 逻辑核对：")
            for ue in row["unparsed_evidence"][:4]:
                lines.append(f"  - 记录 `{ue['record_id']}`.`{ue['field']}`: `{ue['raw_sample']}`")
        if not (row.get("items") or row.get("reward_groups") or row.get("gift_triggers") or row.get("unparsed_evidence")):
            lines.append("- 命中活动表命名特征，但表内无直接奖励/消耗结构（可能为纯 UI/枚举辅助表）。")
        lines.append("")

    lines.extend(["## 方法与边界说明", ""])
    for item in report.get("assumptions") or []:
        lines.append(f"- {item}")
    diff = report.get("channel_diff")
    if diff:
        lines.extend(["", "## 两侧逻辑表名差异", "", f"- 新增 {len(diff['added'])}", f"- 删除 {len(diff['removed'])}", f"- 内容变化 {len(diff['changed'])}"])
    lines.append("")
    return "\n".join(lines)
