"""Scientifically invert monster HP tiers, crit resistance, and normal-attack power from combat JSONL.

Restores the full per-monster statistical pipeline:
1. Scene validation: rejects non-Mijing logs (e.g. PVP duels or zero-monster captures) instead of fabricating stats.
2. Dynamic `skill` table `classify == "shentong"` filtering + configurable version-sensitive `skip_skills` (4700, 5900).
3. Strict `combat_user` channel filtering for player attributes and timestamp-aligned `C_at(ts)` per hit.
4. Fine-grained `(temple, name, class_id, level_hp)` monster grouping (preserving realm sub-tiers like 35 vs 36).
5. 95% Wilson CI, 50% crit-cap detection (`R_cap`), safe upper bound (`R_upper`), and required crit for cap (`c_cap`).
6. Monster normal attack (`skill_id == 3000`, `dmg > 1`) quadratic defense inversion (`atk_quad`) via player `hp_defense`.
7. Default player RID privacy masking (`U12…89`).
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from xian_skills.credibility import build_credibility
from xian_skills.errors import XianError
from xian_skills.protocol.redact import mask_rid

P = 0.8
Q = 0.26
CRIT_LO = 0.01
CRIT_HI = 0.50

# Version-dependent special skills that appear in player->monster hits without standard shentong crit rolls:
# 4700: 飞剑指令 (non-crit command tick); 5900: 言出法随 (0% crit across controlled captures).
DEFAULT_SKIP_SKILLS: frozenset[int] = frozenset({4700, 5900})
DEFAULT_MOTH_NAMES: frozenset[str] = frozenset({"妖蛾"})


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float | None, float | None, float | None]:
    if total <= 0:
        return None, None, None
    ratio = successes / total
    den = 1.0 + z * z / total
    center = (ratio + z * z / (2.0 * total)) / den
    half = z * math.sqrt(ratio * (1.0 - ratio) / total + z * z / (4.0 * total * total)) / den
    return ratio, max(0.0, center - half), min(1.0, center + half)


def invert_resist(
    crit_value: float | None,
    rate: float | None,
    p: float = P,
    q: float = Q,
    crit_lo: float = CRIT_LO,
    crit_hi: float = CRIT_HI,
) -> float | None:
    if crit_value is None or crit_value <= 0 or rate is None:
        return None
    if rate <= crit_lo + 1e-9 or rate >= crit_hi - 1e-9:
        return None
    return q * crit_value * (1.0 - rate) / ((1.0 - p) + p * rate)


def resist_cap(crit_value: float | None, p: float = P, q: float = Q) -> float | None:
    if not crit_value or crit_value <= 0:
        return None
    return q * crit_value / (2.0 - p)


def required_crit_for_cap(resist_value: float | None, p: float = P, q: float = Q) -> float | None:
    """Minimum player crit `C` required to reach the crit-rate cap against `resist_value`."""
    if resist_value is None or resist_value <= 0:
        return None
    return resist_value * (2.0 - p) / q


def invert_attack(damage: float | None, defense: float | None) -> float | None:
    """Invert `d = atk^2 / (atk + D)` (above the 30% minimum damage floor) -> `atk`."""
    if not damage or not defense or damage <= 0 or defense <= 0:
        return None
    return (damage + math.sqrt(damage * damage + 4.0 * damage * defense)) / 2.0


def invert_attack_floor(damage: float | None) -> float | None:
    """Upper-bound attack if `damage` hit the 30% minimum floor (`d = 0.3 * atk`)."""
    if not damage or damage <= 0:
        return None
    return damage / 0.3


def _median(values: list[float | int]) -> float | int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _parse_appear(body: object) -> dict | None:
    if isinstance(body, dict) and "rid" in body:
        return body
    if isinstance(body, list):
        for item in body:
            if isinstance(item, dict) and "rid" in item:
                return item
    return None


def _crit_at(timeline: list[tuple[float, float]], ts: float | None) -> float | None:
    if not timeline:
        return None
    val = timeline[0][1]
    if ts is None:
        return timeline[-1][1]
    for t_pt, c_val in timeline:
        if t_pt <= ts:
            val = c_val
        else:
            break
    return val


def _player_stat_median(attrib: dict[tuple[str, str | None], list[tuple[float, float]]], key: str, prefer: str = "combat_user"):
    if (key, prefer) in attrib and attrib[(key, prefer)]:
        return _median([v for _, v in attrib[(key, prefer)]]), prefer
    # Only fall back to unchanneled `(key, None)` (synthetic logs without channel column), NOT partial sub-channels like `equip`
    if (key, None) in attrib and attrib[(key, None)]:
        return _median([v for _, v in attrib[(key, None)]]), None
    return None, None


def load_skill_classify_map(skills_source: Path | None) -> tuple[dict[int, str], str | None]:
    """Load `{skill_id: classify}` from exported `skill.lua.json` / `skill_part*.json` or a `tables/` directory."""
    if skills_source is None:
        return {}, None
    src = Path(skills_source)
    if not src.exists():
        raise XianError(f"指定的技能表或导表目录不存在：{src}")

    candidate_files: list[Path] = []
    if src.is_file():
        candidate_files.append(src)
    elif src.is_dir():
        # Check direct tables dir or workspace root (`<ws>/tables`)
        tab_dir = src / "tables" if (src / "tables").is_dir() else src
        for pattern in ("skill.lua.json", "skill_part*.lua.json", "skill.lua*.json"):
            for p in sorted(tab_dir.glob(pattern)):
                if p.is_file() and "addition" not in p.name and "attenuation" not in p.name and "sound" not in p.name and "effect" not in p.name:
                    if p not in candidate_files:
                        candidate_files.append(p)
        # Also check `Lua64/` subdir if user passed legacy `tables_full`
        if not candidate_files and (tab_dir / "Lua64").is_dir():
            for p in sorted((tab_dir / "Lua64").glob("skill.lua*.json")):
                if p.is_file():
                    candidate_files.append(p)

    classify_map: dict[int, str] = {}
    for fpath in candidate_files:
        try:
            payload = json.loads(fpath.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
        if isinstance(data, dict):
            items = data.items()
        elif isinstance(data, list):
            items = enumerate(data)
        else:
            continue
        for k, row in items:
            if not isinstance(row, dict):
                continue
            raw_id = row.get("skill_id", row.get("class_id", row.get("id", k)))
            try:
                sid = int(raw_id)
            except (TypeError, ValueError):
                continue
            cls_val = str(row.get("skill_classify_type") or row.get("classify") or "").strip()
            classify_map[sid] = cls_val

    if classify_map:
        return classify_map, str(candidate_files[0] if len(candidate_files) == 1 else src)
    return {}, None


def discover_warehouse_skill_map(warehouse_root: Path | None, channel: str = "official") -> tuple[dict[int, str], str | None]:
    """Auto-discover exported `skill` table from `<warehouse>/indexes/<channel>/pointer.json` if present."""
    if warehouse_root is None:
        return {}, None
    root = Path(warehouse_root)
    ptr = root / "indexes" / channel / "pointer.json"
    if not ptr.is_file():
        return {}, None
    try:
        info = json.loads(ptr.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, None
    tdir = info.get("tables_dir")
    if not tdir or not Path(tdir).is_dir():
        return {}, None
    return load_skill_classify_map(Path(tdir))


def _summarize_crit_group(
    rows: list[dict],
    c_fallback: float | None,
    min_hits: int = 3,
    coef: dict | None = None,
) -> dict:
    n = len(rows)
    crits = sum(1 for h in rows if h["crit"])
    c_vals = [h["C"] for h in rows if h.get("C")]
    c_med = _median(c_vals) if c_vals else c_fallback
    rate, low, high = wilson(crits, n)

    spec = coef or {}
    p = float(spec.get("p", P))
    q = float(spec.get("q", Q))
    crit_lo = float(spec.get("lo", CRIT_LO))
    crit_hi = float(spec.get("hi", CRIT_HI))
    small_sample = n < min_hits
    r_hat = invert_resist(c_med, rate, p, q, crit_lo, crit_hi) if not small_sample else None
    if low is None or small_sample:
        r_upper = None
    elif low >= crit_hi - 1e-9:
        r_upper = resist_cap(c_med, p, q)
    else:
        r_upper = invert_resist(c_med, low, p, q, crit_lo, crit_hi)

    at_cap = rate is not None and rate >= crit_hi - 1e-9
    ci_cap = high is not None and high >= CRIT_HI - 1e-6

    if small_sample:
        r_est = None
        how = f"样本过少 (n={n} < {min_hits})，不输出点估"
    elif r_hat is not None:
        r_est = r_hat
        how = "invert(实测会心率)"
    elif at_cap or ci_cap:
        r_est = resist_cap(c_med, p, q)
        how = "贴顶 50%，取刚触顶会抗上界 R_cap"
    else:
        r_est = None
        how = "会心率贴近 1% 下限或缺少玩家会心面板，无法反解"

    return {
        "n": n,
        "crits": crits,
        "rate": rate,
        "ci": [low, high],
        "C_med": c_med,
        "R_est": r_est,
        "R_upper": r_upper,
        "R_cap": resist_cap(c_med, p, q),
        "c_cap_est": required_crit_for_cap(r_est, p, q),
        "c_cap_upper": required_crit_for_cap(r_upper, p, q),
        "at_cap": at_cap,
        "small_sample": small_sample,
        "how": how,
    }


def _collect_round_files(path: Path) -> list[tuple[str, str, str, Path]]:
    """Return `[(round_id, temple, target, jsonl_path)]` for a single file or a multi-round directory."""
    path = Path(path)
    if path.is_file():
        temple = ""
        target = ""
        readme = path.parent / "README.md"
        if readme.is_file():
            for line in readme.read_text(encoding="utf-8", errors="replace").splitlines():
                cells = [c.strip() for c in line.split("|")]
                if len(cells) >= 3 and cells[1] == "秘境" and not temple:
                    temple = cells[2]
                if len(cells) >= 3 and cells[1] == "目标" and not target:
                    target = cells[2]
        return [(path.parent.name or "single", temple or "默认秘境", target, path)]

    if not path.is_dir():
        raise XianError(f"抓包路径不存在：{path}")

    rounds_dir = path / "rounds"
    if rounds_dir.is_dir():
        items = []
        for sub in sorted(rounds_dir.iterdir()):
            cap = sub / "cap.jsonl"
            if sub.is_dir() and cap.is_file():
                single_list = _collect_round_files(cap)
                items.extend(single_list)
        if items:
            return items

    direct_cap = path / "cap.jsonl"
    if direct_cap.is_file():
        return _collect_round_files(direct_cap)

    jsonl_files = sorted(path.glob("*.jsonl"))
    if jsonl_files:
        return [(f.stem, "默认秘境", "", f) for f in jsonl_files]

    raise XianError(f"在 {path} 中没有找到 cap.jsonl。")


def _parse_single_round(path: Path) -> dict:
    monsters: dict[str, dict] = {}
    users: dict[str, dict] = {}
    hp_events: list[dict] = []
    raw_attribs: list[tuple[float, str, str, float, str | None]] = []
    raw_hits: list[dict] = []
    pvp_markers: int = 0

    seq = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            seq += 1
            raw_ts = record.get("ts")
            ts = float(raw_ts) if isinstance(raw_ts, (int, float)) else float(seq)
            msg = record.get("msg")
            if not isinstance(msg, list) or not msg:
                continue
            mid = msg[0]
            if mid in ("show_battle_start", "player_pk_op", "room_pk_op", "arena_op", "xianmo_pvp_op"):
                pvp_markers += 1
            if mid == "appear" and len(msg) > 1:
                d = _parse_appear(msg[1])
                if not d:
                    continue
                ent_type = d.get("type")
                rid = str(d.get("rid") or "")
                if not rid:
                    continue
                if "_player_pk" in rid or "_oppo" in rid:
                    pvp_markers += 1
                if ent_type == "monster":
                    monsters[rid] = d
                    hp_events.append(d)
                elif ent_type in ("user", "player") or rid.startswith("U"):
                    users[rid] = d
            elif mid == "attrib_update" and len(msg) > 1 and isinstance(msg[1], list):
                p = msg[1]
                if len(p) >= 4 and isinstance(p[1], str) and isinstance(p[3], (int, float)):
                    ch = str(p[4]) if len(p) > 4 and p[4] is not None else None
                    raw_attribs.append((ts, str(p[0]), p[1], float(p[3]), ch))
            elif mid == "skill_hit" and len(msg) > 1 and isinstance(msg[1], list) and len(msg[1]) >= 8:
                p = msg[1]
                spec = p[7]
                is_crit = bool(spec[0]) if isinstance(spec, list) and spec else False
                sid = p[2] if isinstance(p[2], int) else None
                atk_s = str(p[0])
                tgt_s = str(p[3])
                if "_player_pk" in atk_s or "_player_pk" in tgt_s or "_oppo" in atk_s or "_oppo" in tgt_s:
                    pvp_markers += 1
                raw_hits.append(
                    {
                        "ts": ts,
                        "atk": atk_s,
                        "caster": p[1],
                        "sid": sid,
                        "tgt": tgt_s,
                        "dmg": float(p[4] or 0),
                        "crit": is_crit,
                    }
                )

    return {
        "monsters": monsters,
        "users": users,
        "hp_events": hp_events,
        "raw_attribs": raw_attribs,
        "raw_hits": raw_hits,
        "pvp_markers": pvp_markers,
    }


def _detect_player_rid(parsed_rounds: list[dict], explicit_me: str | None) -> str | None:
    if explicit_me:
        return str(explicit_me)
    # Priority 1: `combat_user` attrib_update owner
    combat_user_counts: Counter[str] = Counter()
    unchanneled_counts: Counter[str] = Counter()
    for pr in parsed_rounds:
        for _ts, rid, _key, _val, ch in pr["raw_attribs"]:
            if ch == "combat_user":
                combat_user_counts[rid] += 1
            elif ch is None:
                unchanneled_counts[rid] += 1
    if combat_user_counts:
        return combat_user_counts.most_common(1)[0][0]
    if unchanneled_counts:
        return unchanneled_counts.most_common(1)[0][0]

    # Priority 2: Attacker hitting known monsters (`tgt in monsters` or `M*`)
    monster_rids = {rid for pr in parsed_rounds for rid in pr["monsters"]}
    atk_on_monster: Counter[str] = Counter()
    all_atk: Counter[str] = Counter()
    for pr in parsed_rounds:
        for h in pr["raw_hits"]:
            atk = h["atk"]
            tgt = h["tgt"]
            all_atk[atk] += 1
            if tgt in monster_rids or (atk.startswith("U") and tgt.startswith("M")):
                atk_on_monster[atk] += 1
    if atk_on_monster:
        return atk_on_monster.most_common(1)[0][0]
    if all_atk:
        return all_atk.most_common(1)[0][0]
    return None


def load_crit_coefficients(skills_source: Path | None) -> dict:
    """Read crit coefficients from an exported calc table. Built-in numbers are only a fallback."""
    fallback = {
        "p": P,
        "q": Q,
        "lo": CRIT_LO,
        "hi": CRIT_HI,
        "source": "builtin_default",
        "evidence_class": "builtin_default",
    }
    if skills_source is None:
        return fallback
    src = Path(skills_source)
    tab = src / "tables" if src.is_dir() and (src / "tables").is_dir() else src
    if not tab.is_dir():
        return fallback
    cand = None
    for pattern in ("calc.lua.json", "calc.lua*.json"):
        for path in sorted(tab.glob(pattern)):
            if path.is_file() and "capacity" not in path.name:
                cand = path
                break
        if cand is not None:
            break
    if cand is None:
        return fallback
    try:
        payload = json.loads(cand.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback
    data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
    if not isinstance(data, dict):
        return fallback

    def _value(key: str, default: float) -> float:
        node = data.get(key)
        if isinstance(node, dict) and "value" in node:
            node = node["value"]
        if isinstance(node, (int, float)) and not isinstance(node, bool):
            return float(node)
        return default

    lo, hi = CRIT_LO, CRIT_HI
    span = data.get("crit_range")
    if isinstance(span, dict):
        span = span.get("value")
    if isinstance(span, list) and len(span) >= 2:
        lo, hi = float(span[0]) / 100.0, float(span[1]) / 100.0
    return {
        "p": _value("crit_coefficient_p", P),
        "q": _value("crit_coefficient_q", Q),
        "lo": lo,
        "hi": hi,
        "source": cand.name,
        "evidence_class": "A",
    }


def summarize_jsonl(
    path: Path,
    me: str | None = None,
    *,
    skills_source: Path | None = None,
    warehouse_root: Path | None = None,
    channel: str = "official",
    skip_skills: set[int] | frozenset[int] = DEFAULT_SKIP_SKILLS,
    redact_player: bool = True,
    strict_scene: bool = False,
    min_hits: int = 3,
) -> dict:
    round_specs = _collect_round_files(Path(path))
    parsed_rounds = []
    for rid, temple, target, fpath in round_specs:
        if temple == "预抓":
            continue
        pr = _parse_single_round(fpath)
        pr["round_id"] = rid
        pr["temple"] = temple
        pr["target"] = target
        parsed_rounds.append(pr)

    total_monsters = sum(len(pr["monsters"]) for pr in parsed_rounds)
    total_users = len({u for pr in parsed_rounds for u in pr["users"]})
    total_raw_hits = sum(len(pr["raw_hits"]) for pr in parsed_rounds)
    total_pvp_markers = sum(pr.get("pvp_markers", 0) for pr in parsed_rounds)
    pvp_hits = sum(
        1
        for pr in parsed_rounds
        for h in pr["raw_hits"]
        if (h["atk"].startswith("U") or h["atk"] in pr["users"])
        and (h["tgt"].startswith("U") or h["tgt"] in pr["users"])
        and h["tgt"] not in pr["monsters"]
    )
    pve_monster_hits = sum(
        1
        for pr in parsed_rounds
        for h in pr["raw_hits"]
        if h["tgt"] in pr["monsters"] and "_oppo" not in h["tgt"] and "_player_pk" not in h["tgt"]
    )
    pk_tagged_monsters = sum(
        1
        for pr in parsed_rounds
        for rid in pr["monsters"]
        if "_player_pk" in rid or "_oppo" in rid
    )

    # Scene check: a duel can be mostly hits on summons. Those rids are excluded from
    # pve_monster_hits, so comparing hit counts alone would accept the log as mijing.
    is_pvp_duel = (
        pk_tagged_monsters > 0
        or (total_pvp_markers > 0 and pvp_hits > pve_monster_hits)
        or (total_monsters == 0 and (pvp_hits > 0 or total_users >= 2))
    )
    if total_monsters == 0 or is_pvp_duel:
        scene_type = "pvp_duel" if is_pvp_duel else "no_monster_combat"
        reason = (
            f"检测到非秘境场景（scene={scene_type}：monster appear={total_monsters}，PVP切磋标记={total_pvp_markers}，玩家间命中={pvp_hits}）。"
            "秘境怪物反推仅适用于秘境挂机战斗日志（PVP 切磋中的召唤物不应作为秘境怪反推）；PVP 切磋请使用 `xian capture battles` 或 `xian research pvp`。"
        )
        rejection = {
            "evidence": "capture_sample",
            "scene_check": {
                "is_mijing": False,
                "scene_type": scene_type,
                "rejected": True,
                "monster_appears": total_monsters,
                "pvp_markers": total_pvp_markers,
                "pvp_hits": pvp_hits,
                "reason": reason,
            },
            "monsters": total_monsters,
            "hits": 0,
            "crits": 0,
            "crit_rate": None,
            "crit_rate_ci": [None, None],
            "resist_estimate": None,
            "resist_cap": None,
            "hypothesis": True,
        }
        if strict_scene:
            raise XianError(reason, code=1, payload=rejection)
        return rejection

    detected_me = _detect_player_rid(parsed_rounds, me)
    display_me = mask_rid(detected_me) if redact_player else detected_me

    # Load `skill` table classify map (explicit > warehouse auto-discovery)
    classify_map, skill_table_used = load_skill_classify_map(skills_source)
    if not classify_map and warehouse_root is not None:
        classify_map, skill_table_used = discover_warehouse_skill_map(warehouse_root, channel=channel)
    coef_source = skills_source
    if coef_source is None and skill_table_used:
        coef_source = Path(skill_table_used)
        if coef_source.is_file():
            coef_source = coef_source.parent
    crit_coef = load_crit_coefficients(coef_source)

    all_monster_rids = {m_rid for pr in parsed_rounds for m_rid in pr["monsters"]}
    seen_outgoing_sids = {
        h["sid"]
        for pr in parsed_rounds
        for h in pr["raw_hits"]
        if h["sid"] is not None
        and (detected_me is None or h["atk"] == detected_me)
        and (h["tgt"] in pr["monsters"] or h["tgt"] in all_monster_rids or h["tgt"].startswith("M"))
    }

    # Enforce `classify == "shentong"` when explicit `skills_source` is supplied OR auto-discovered map covers seen IDs
    enforce_shentong = bool(classify_map) and (
        skills_source is not None or any(sid in classify_map for sid in seen_outgoing_sids)
    )
    if enforce_shentong:
        skill_filter_status = "verified_shentong_only"
    else:
        skill_filter_status = "degraded_no_skill_table"

    c_all: list[float] = []
    player_by_round: dict[str, dict] = {}
    d_by_round: dict[str, float | None] = {}

    group_hp: dict[tuple, Counter] = defaultdict(Counter)
    group_meta: dict[tuple, dict] = {}
    group_rounds: dict[tuple, set[str]] = defaultdict(set)
    group_targets: dict[tuple, Counter] = defaultdict(Counter)

    outgoing_shentong_hits: list[dict] = []
    non_shentong_filtered = 0
    skip_skill_filtered = 0
    incoming_aa_by_monster: dict[tuple[str, str], list[float]] = defaultdict(list)
    incoming_aa_by_tier: dict[tuple, list[float]] = defaultdict(list)

    for pr in parsed_rounds:
        rid = pr["round_id"]
        temple = pr["temple"]
        attrib_map: dict[tuple[str, str | None], list[tuple[float, float]]] = defaultdict(list)
        crit_timeline_combat: list[tuple[float, float]] = []
        crit_timeline_unchanneled: list[tuple[float, float]] = []

        for ts, ent_rid, key, val, ch in pr["raw_attribs"]:
            if detected_me is not None and ent_rid != detected_me:
                continue
            attrib_map[(key, ch)].append((ts, val))
            if key == "crit_chance":
                if ch == "combat_user":
                    crit_timeline_combat.append((ts, val))
                elif ch is None:
                    crit_timeline_unchanneled.append((ts, val))

        crit_timeline = crit_timeline_combat if crit_timeline_combat else crit_timeline_unchanneled
        crit_timeline.sort(key=lambda x: x[0])
        c_all.extend(v for _, v in crit_timeline)

        p_row: dict = {}
        for p_key in ("crit_chance", "hp_attack", "mp_attack", "hp_defense", "mp_defense", "hp_max", "pve_attack"):
            val, ch_used = _player_stat_median(attrib_map, p_key)
            if val is not None:
                p_row[p_key] = val
                p_row[f"{p_key}_channel"] = ch_used
        player_by_round[rid] = p_row
        d_by_round[rid] = p_row.get("hp_defense")

        for d in pr["hp_events"]:
            nm = d.get("name") or "?"
            cls_id = d.get("class_id")
            lv_hp = d.get("level_hp")
            hmax = int(d.get("hp_max") or d.get("hp") or 0)
            gkey = (temple, nm, cls_id, lv_hp)
            group_hp[gkey][hmax] += 1
            group_rounds[gkey].add(rid)
            if pr["target"]:
                group_targets[gkey][pr["target"]] += 1
            group_meta[gkey] = {"level": d.get("level")}

        for h in pr["raw_hits"]:
            atk = h["atk"]
            tgt = h["tgt"]
            sid = h["sid"]

            # Outgoing player -> monster
            if (detected_me is None or atk == detected_me) and (tgt in pr["monsters"] or tgt.startswith("M")):
                if sid in skip_skills:
                    skip_skill_filtered += 1
                    continue
                if enforce_shentong and classify_map.get(sid) != "shentong":
                    non_shentong_filtered += 1
                    continue
                m_info = pr["monsters"].get(tgt) or {}
                hit_copy = {
                    **h,
                    "round_id": rid,
                    "temple": temple,
                    "monster_name": m_info.get("name"),
                    "class_id": m_info.get("class_id"),
                    "level_hp": m_info.get("level_hp"),
                    "C": _crit_at(crit_timeline, h["ts"]),
                }
                outgoing_shentong_hits.append(hit_copy)

            # Incoming monster normal attack (`skill_id == 3000`, `dmg > 1`) -> player
            if (atk in pr["monsters"] or atk.startswith("M")) and (detected_me is None or tgt == detected_me):
                if sid == 3000 and h["dmg"] > 1:
                    m_info = pr["monsters"].get(atk) or {}
                    nm = m_info.get("name") or "?"
                    incoming_aa_by_monster[(temple, nm)].append(h["dmg"])
                    incoming_aa_by_tier[(temple, nm, m_info.get("class_id"), m_info.get("level_hp"))].append(h["dmg"])

    c_fallback = _median(c_all)
    d_vals = [v for v in d_by_round.values() if v]
    d_med = _median(d_vals)

    # 1. Monster HP tier distribution (`appear_groups`)
    appear_groups = []
    for gkey in sorted(group_hp.keys(), key=lambda x: (str(x[0]), str(x[1]), str(x[2]), str(x[3]))):
        temple, nm, cls_id, lv_hp = gkey
        cnt = group_hp[gkey]
        mode_hp, mode_n = cnt.most_common(1)[0]
        top_target = group_targets[gkey].most_common(1)[0][0] if group_targets[gkey] else ""
        kind = "moth" if nm in DEFAULT_MOTH_NAMES else ("elite" if "精英" in top_target else "normal")
        appear_groups.append(
            {
                "temple": temple,
                "name": nm,
                "class_id": cls_id,
                "level_hp": lv_hp,
                "level": group_meta[gkey].get("level"),
                "kind_guess": kind,
                "hp_max_mode": mode_hp,
                "hp_max_counts": {str(k): v for k, v in cnt.most_common()},
                "n": sum(cnt.values()),
                "n_mode": mode_n,
                "rounds": sorted(group_rounds[gkey]),
            }
        )

    # 2. Per-monster crit resistance inversion (`monster_crit`) + per-tier (`monster_tier_crit`)
    bags_by_name: dict[tuple[str, str], list[dict]] = defaultdict(list)
    bags_by_tier: dict[tuple, list[dict]] = defaultdict(list)
    for h in outgoing_shentong_hits:
        if not h.get("monster_name"):
            continue
        bags_by_name[(h["temple"], h["monster_name"])].append(h)
        bags_by_tier[(h["temple"], h["monster_name"], h.get("class_id"), h.get("level_hp"))].append(h)

    monster_crit = []
    for (temple, nm), bag in sorted(bags_by_name.items()):
        summary = _summarize_crit_group(bag, c_fallback, min_hits=min_hits, coef=crit_coef)
        by_sid: dict[int, list[dict]] = defaultdict(list)
        for h in bag:
            if h["sid"] is not None:
                by_sid[h["sid"]].append(h)
        skill_breakdown = []
        for sid, sub in sorted(by_sid.items(), key=lambda kv: -len(kv[1]))[:6]:
            ss = _summarize_crit_group(sub, c_fallback, min_hits=min_hits, coef=crit_coef)
            skill_breakdown.append({"skill_id": sid, "n": ss["n"], "crits": ss["crits"], "rate": ss["rate"], "R_est": ss["R_est"]})
        monster_crit.append({"temple": temple, "name": nm, **summary, "by_skill": skill_breakdown})

    monster_tier_crit = []
    for (temple, nm, cls_id, lv_hp), bag in sorted(bags_by_tier.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]), str(kv[0][2]), str(kv[0][3]))):
        summary = _summarize_crit_group(bag, c_fallback, min_hits=min_hits, coef=crit_coef)
        monster_tier_crit.append({"temple": temple, "name": nm, "class_id": cls_id, "level_hp": lv_hp, **summary})

    # 3. Monster normal attack (`skill_id == 3000`) quadratic inversion (`monster_aa`)
    monster_aa = []
    for (temple, nm), dmgs in sorted(incoming_aa_by_monster.items()):
        d_val = _median(dmgs)
        monster_aa.append(
            {
                "temple": temple,
                "name": nm,
                "n": len(dmgs),
                "damage_med": d_val,
                "damage_min": min(dmgs),
                "damage_max": max(dmgs),
                "player_hp_defense": d_med,
                "atk_quad": invert_attack(d_val, d_med),
                "atk_floor": invert_attack_floor(d_val),
            }
        )

    # Top-level summary (keeps backward compatibility with `hits`, `crits`, `crit_rate`, `resist_estimate`, `monsters`)
    overall_n = len(outgoing_shentong_hits)
    overall_crits = sum(1 for h in outgoing_shentong_hits if h["crit"])
    overall_rate, overall_lo, overall_hi = wilson(overall_crits, overall_n)
    overall_resist = invert_resist(
        c_fallback,
        overall_rate,
        float(crit_coef.get("p", P)),
        float(crit_coef.get("q", Q)),
        float(crit_coef.get("lo", CRIT_LO)),
        float(crit_coef.get("hi", CRIT_HI)),
    )
    damages = [h["dmg"] for h in outgoing_shentong_hits if h["dmg"] > 0]

    warnings: list[str] = []
    if not enforce_shentong:
        warnings.append(
            "未加载导出的 skill 配置表，当前无法按 classify=='shentong' 剔除非神通伤害（法宝/灵兽/状态跳字），"
            "会心率可能被低估、会抗可能被高估；正式研究请先运行 `xian lua build` 或通过 `--tables` 传入导表目录。"
        )
    if d_med is None and monster_aa:
        warnings.append("本场抓包未捕获玩家 combat_user 物防 (hp_defense)，怪物普攻仅保留落地中位伤害，无法二次方程反解真实物攻。")

    unique_monsters = {}
    for pr in parsed_rounds:
        for m_rid, m_data in pr["monsters"].items():
            unique_monsters[m_rid] = {"name": m_data.get("name"), "class_id": m_data.get("class_id"), "level_hp": m_data.get("level_hp")}

    return {
        "experimental": True,
        "evidence_class": {
            "hit_counts": "A",
            "crit_coefficients": crit_coef.get("evidence_class"),
            "resist_and_attack_inversion": "D",
        },
        "crit_coefficients": crit_coef,
        "evidence": "capture_sample",
        "scene_check": {
            "is_mijing": True,
            "scene_type": "mijing_combat",
            "rejected": False,
            "rounds_loaded": len(parsed_rounds),
            "monster_appears": total_monsters,
        },
        "filtering": {
            "skill_filter_status": skill_filter_status,
            "skill_table_source": skill_table_used,
            "skip_skills": sorted(skip_skills),
            "skip_skills_note": "默认剔除 4700（飞剑指令）与 5900（言出法随，无会心判定）；此例外规则依赖客户端版本，可通过参数覆盖。",
            "non_shentong_filtered": non_shentong_filtered,
            "skip_skill_filtered": skip_skill_filtered,
        },
        "limitation": (
            "反推仅代表本场抓包观测。会抗按 monster 实体分组并仅统计 classify=='shentong' 命中；"
            "会心贴近 50% 封顶时只能给出会抗上界 R_cap；普攻反解假定未触发 30% 保底且未计入 95%~105% 随机波动与额外 PVE 减伤。"
        ),
        "warnings": warnings,
        "player": display_me,
        "player_redacted": bool(redact_player and display_me != detected_me),
        "player_panel_by_round": player_by_round,
        "player_crit_median": c_fallback,
        "player_crit_range": [min(c_all), max(c_all)] if c_all else None,
        "player_hp_defense_median": d_med,
        "monsters": len(unique_monsters),
        "monster_sample": list(unique_monsters.values())[:8],
        "appear_groups": appear_groups,
        "monster_crit": monster_crit,
        "monster_tier_crit": monster_tier_crit,
        "monster_aa": monster_aa,
        "hits": overall_n,
        "crits": overall_crits,
        "crit_rate": overall_rate,
        "crit_rate_ci": [overall_lo, overall_hi],
        "resist_estimate": overall_resist,
        "resist_cap": resist_cap(c_fallback, float(crit_coef.get("p", P)), float(crit_coef.get("q", Q))),
        "damage_median": _median(damages),
        "hypothesis": True,
        "credibility": build_credibility(
            data_completeness="partial",
            evidence_sources=[{"kind": "capture", "ref": str(path)}] + ([{"kind": "table", "ref": skill_table_used}] if skill_table_used else []),
            verified_facts=[
                "分组、命中次数和暴击次数来自本场 jsonl 的 appear / skill_hit 计数。",
            ],
            model_assumptions=[
                "会抗反解使用内置系数 p=0.8、q=0.26 与 1%–50% 截断；未读取本场 calc.lua 时，这些系数可能与当前客户端不一致。",
                "普攻物攻反解假定伤害高于 30% 保底，且未扣除 95%–105% 随机波动和其他减伤。",
                "默认跳过技能 4700 与 5900，这条例外依赖已观察过的客户端版本，可用参数覆盖。",
                "顶层 resist_estimate 把不同怪物混在一起，研究结论应使用 monster_crit / monster_tier_crit。",
            ],
            unverified_boundaries=[
                "服务端结算、未下发的减伤和样本外怪物不在本报告的确定范围内。",
            ],
        ),
    }


def format_mijing_markdown(report: dict) -> str:
    lines = [
        "# 秘境怪物抓包反推报告",
        "",
        f"- 玩家标识: `{report.get('player') or '未知'}` | 轮次数: `{report.get('scene_check', {}).get('rounds_loaded', 0)}` | 怪物实体数: `{report.get('monsters', 0)}`",
        f"- 技能过滤状态: `{report.get('filtering', {}).get('skill_filter_status')}` (已剔除非神通 `{report.get('filtering', {}).get('non_shentong_filtered', 0)}` 次 / 特殊技能 `{report.get('filtering', {}).get('skip_skill_filtered', 0)}` 次)",
        f"- 玩家实战会心中位 (`combat_user`): `{report.get('player_crit_median')}` | 玩家物防中位 (`hp_defense`): `{report.get('player_hp_defense_median')}`",
    ]
    for w in report.get("warnings") or []:
        lines.append(f"- **注意**: {w}")

    lines.extend(["", "## 1. 怪物气血档位 (`appear` 按 `temple + name + class_id + level_hp`)", "", "| 秘境 | 名称 | class_id | level_hp | 类型 | 出现次数 | 气血众数 (`hp_max`) |", "|---|---|---:|---:|---|---:|---:|"])
    for g in report.get("appear_groups") or []:
        lines.append(
            f"| {g['temple']} | {g['name']} | {g.get('class_id')} | {g.get('level_hp')} | {g['kind_guess']} | {g['n']} | {g['hp_max_mode']} |"
        )

    lines.extend(["", "## 2. 怪物会抗反推（仅计 `shentong` 命中 + 实时 `C_at(ts)`）", "", "| 秘境 | 怪物 | 神通暴击/总命中 | 实测暴击率 (95% CI) | 会抗点估 `R_est` | 会抗安全上界 `R_upper` | 满暴所需会心 `c_cap_upper` | 判定说明 |", "|---|---|---:|---|---:|---:|---:|---|"])
    for m in report.get("monster_crit") or []:
        rate_s = f"{m['rate'] * 100:.2f}%" if m.get("rate") is not None else "N/A"
        ci = m.get("ci") or [None, None]
        ci_s = f"[{ci[0] * 100:.1f}%, {ci[1] * 100:.1f}%]" if ci[0] is not None else "N/A"
        r_est_s = f"{m['R_est']:.0f}" if m.get("R_est") is not None else "N/A"
        r_up_s = f"{m['R_upper']:.0f}" if m.get("R_upper") is not None else "N/A"
        ccap_s = f"{m['c_cap_upper']:.0f}" if m.get("c_cap_upper") is not None else "N/A"
        lines.append(f"| {m['temple']} | {m['name']} | {m['crits']}/{m['n']} | {rate_s} {ci_s} | {r_est_s} | {r_up_s} | {ccap_s} | {m['how']} |")

    if report.get("monster_aa"):
        lines.extend(["", "## 3. 怪物普攻 (`skill 3000`) 落地与真实物攻反解", "", "| 秘境 | 怪物 | 样本数 | 落地中位伤害 | 二次方程反解物攻 `atk_quad` | 30%保底上界 `atk_floor` |", "|---|---|---:|---:|---:|---:|"])
        for aa in report["monster_aa"]:
            aq = f"{aa['atk_quad']:.0f}" if aa.get("atk_quad") is not None else "缺物防"
            af = f"{aa['atk_floor']:.0f}" if aa.get("atk_floor") is not None else "N/A"
            lines.append(f"| {aa['temple']} | {aa['name']} | {aa['n']} | {aa['damage_med']:.0f} | {aq} | {af} |")

    lines.extend(["", f"> 边界说明：{report.get('limitation', '')}"])
    return "\n".join(lines)
