"""Client-side PVP combat pipeline, 12 classify multipliers, skill scale assembly, and marginal build comparison.

All coefficients and formulas describe client-side configuration and display/combat helpers.
They are accompanied by explicit credibility boundaries and are not a substitute for server settlement verification.
"""

from __future__ import annotations

import json
from pathlib import Path

from xian_skills.credibility import build_credibility
from xian_skills.errors import XianError

HIT_M, HIT_N = 0.9, 0.15
HIT_RANGE = (25.0, 99.0)
CRIT_P, CRIT_Q = 0.8, 0.26
CRIT_RANGE = (1.0, 50.0)
CRIT_DMG_BASE = 150.0
DIM_RATE, DIM_LIMIT = 0.1, 50.0
EX_PROB, EX_RATE, EX_LIMIT = 30.0, 0.1, 40.0
ATTACK_RANDOM = (95, 105)
HEARTBEAT = 1.4
ENDURANCE_FACTOR, ENDURANCE_THRESHOLD = 0.1, 100.0
MIN_DAMAGE_FLOOR_RATIO = 0.30
ATTEN = {0: 1.0, 1: 1.0, 2: 1.0, 3: 0.95, 4: 0.90, 5: 0.85}
ATTEN_DEFAULT = 0.80

# Objective 12 `skill_classify_type` values present in client `skill.lua`
SKILL_CLASSIFY_TYPES = (
    "shentong",
    "fabao",
    "gvg_beast",
    "pet",
    "benyuan",
    "xianling",
    "talisman",
    "xianshu",
    "gubao",
    "mishu",
    "lingyu",
    "ghost",
)

EVIDENCE = "client_config_defaults"


def clamp(value, low, high):
    return max(low, min(high, value))


def hit_rate(hitrate, dodge, hit_m=HIT_M, hit_n=HIT_N, hit_range=HIT_RANGE):
    if hitrate <= 0 or dodge <= 0:
        return None
    return clamp(hitrate / (hitrate * hit_m + dodge * hit_n) * 100, *hit_range)


def crit_rate(crit, crit_resist, crit_p=CRIT_P, crit_q=CRIT_Q, crit_range=CRIT_RANGE):
    if crit <= 0 or crit_resist <= 0:
        return None
    return clamp(100 - crit_resist / (crit_resist * crit_p + crit * crit_q) * 100, *crit_range)


def pierce(my_dim, op_dim, rate=DIM_RATE, limit=DIM_LIMIT):
    return clamp(max(0.0, my_dim - op_dim) * rate, 0.0, limit)


def block(my_ex, op_ex, rate=EX_RATE, prob=EX_PROB, limit=EX_LIMIT):
    value = clamp(max(0.0, my_ex - op_ex) * rate, 0.0, limit)
    return value, value * prob / 100.0


def skill_atten(user_rank, skill_rank, atten_map: dict[int, float] | None = None):
    delta = min(13, max(0, int(user_rank) - int(skill_rank)))
    if atten_map and delta in atten_map:
        return float(atten_map[delta])
    return ATTEN.get(delta, ATTEN_DEFAULT)


def endurance_reduce(endurance, layers):
    return min(100.0, endurance * max(1, layers) * ENDURANCE_FACTOR)


def quadratic_base_damage(
    attack: float,
    defense: float,
    pierce_percent: float = 0.0,
    floor_ratio: float = MIN_DAMAGE_FLOOR_RATIO,
) -> dict:
    """Client quadratic attack-defense base damage `max(floor_ratio * A, A^2 / (A + D_eff))`."""
    atk = max(0.0, float(attack))
    raw_def = max(0.0, float(defense))
    p_pct = clamp(float(pierce_percent or 0.0), 0.0, 100.0)
    d_eff = raw_def * (1.0 - p_pct / 100.0)
    if atk <= 0:
        return {
            "attack": 0.0,
            "effective_defense": d_eff,
            "raw_quadratic": 0.0,
            "floor_damage": 0.0,
            "base_damage": 0.0,
            "floor_triggered": False,
        }
    raw_quad = (atk * atk) / (atk + d_eff) if (atk + d_eff) > 0 else atk
    floor_dmg = atk * float(floor_ratio)
    floor_hit = raw_quad < floor_dmg
    return {
        "attack": round(atk, 4),
        "effective_defense": round(d_eff, 4),
        "raw_quadratic": round(raw_quad, 4),
        "floor_damage": round(floor_dmg, 4),
        "base_damage": round(max(raw_quad, floor_dmg), 4),
        "floor_triggered": floor_hit,
    }


def _find_table_file(tables_dir: Path, prefix: str, exclude_substrings: tuple[str, ...] = ()) -> Path | None:
    tab = Path(tables_dir)
    if (tab / "tables").is_dir():
        tab = tab / "tables"
    candidates = []
    for root in (tab, tab / "Lua64"):
        if not root.is_dir():
            continue
        for pat in (f"{prefix}.lua*.json", f"{prefix}.json"):
            for cand in sorted(root.glob(pat)):
                if cand.is_file() and not any(ex in cand.name for ex in exclude_substrings):
                    candidates.append(cand)
    if len(candidates) > 1:
        names = "、".join(str(path.relative_to(tab)) for path in candidates[:5])
        raise XianError(f"{prefix} 有多份候选表：{names}。请先核对版本和实际加载的表，指定单份导表目录。")
    return candidates[0] if candidates else None


def assemble_skill_multiplier(
    tables_dir: Path,
    skill_id: int | str,
    *,
    skill_level: int = 1,
    addition_rank: int = 0,
    user_rank: int | None = None,
) -> dict:
    """Dynamically assemble client skill multiplier from local exported `skill`, `skill_addition_config`, and `skill_attenuation` tables."""
    skill_file = _find_table_file(
        tables_dir,
        "skill",
        exclude_substrings=("addition", "attenuation", "sound", "effect", "_attack", "_damage", "_cast"),
    )
    if skill_file is None:
        raise XianError(f"在目录 {tables_dir} 中未找到导出的 skill.lua.json 配置表")

    sk_payload = json.loads(skill_file.read_text(encoding="utf-8"))
    sk_data = sk_payload.get("data") if isinstance(sk_payload, dict) and "data" in sk_payload else sk_payload
    if not isinstance(sk_data, dict):
        raise XianError(f"技能表结构异常：{skill_file}")

    sid_str = str(skill_id)
    sid_int = int(skill_id) if sid_str.isdigit() else None
    row = sk_data.get(sid_str)
    if row is None and sid_int is not None:
        for v in sk_data.values():
            if isinstance(v, dict) and v.get("skill_id") == sid_int:
                row = v
                break
    if not isinstance(row, dict):
        raise XianError(f"在 {skill_file.name} 中未找到技能 ID={skill_id}")

    lv = max(1, int(skill_level))
    atk_scale = row.get("attack_scale")
    curve_file = None
    if isinstance(atk_scale, str):
        from xian_skills.query.engine import _table_payload

        curve_file = _find_table_file(tables_dir, "curve")
        curves = _table_payload(curve_file) if curve_file else None
        curve_row = curves[lv - 1] if isinstance(curves, list) and lv <= len(curves) else None
        if isinstance(curves, dict):
            curve_row = curves.get(str(lv))
        if not isinstance(curve_row, dict) or type(curve_row.get(atk_scale)) not in (int, float):
            raise XianError(f"无法读取 curve 表第 {lv} 级的 {atk_scale}，不能估算技能倍率。")
        as_base, as_grow = curve_row[atk_scale], 0.0
    elif isinstance(atk_scale, list) and 1 <= len(atk_scale) <= 2 and all(type(v) in (int, float) for v in atk_scale):
        as_base = atk_scale[0]
        as_grow = atk_scale[1] if len(atk_scale) > 1 else 0.0
    elif type(atk_scale) in (int, float):
        as_base, as_grow = atk_scale, 0.0
    else:
        raise XianError(f"技能 {skill_id} 没有可识别的 attack_scale，不能估算倍率。")
    linear_scale = as_base + (lv - 1) * as_grow

    milestone_bonus = 0.0
    milestones_hit: list[dict] = []
    for ms in row.get("level_attack_scale") or []:
        if isinstance(ms, dict):
            req_lv = int(ms.get("level") or 0)
            val = float(ms.get("val") or 0.0)
            if req_lv > 0 and lv >= req_lv:
                milestone_bonus += val
                milestones_hit.append({"level": req_lv, "val": val})

    addition_bonus = 0.0
    add_file = _find_table_file(tables_dir, "skill_addition_config") if addition_rank > 0 else None
    if addition_rank < 0:
        raise XianError("仙界进阶不能为负数。")
    if addition_rank > 0:
        if add_file is None or sid_int is None:
            raise XianError("仙界进阶需要 skill_addition_config 和数值技能 ID。")
        add_payload = json.loads(add_file.read_text(encoding="utf-8"))
        add_data = add_payload.get("data") if isinstance(add_payload, dict) and "data" in add_payload else add_payload
        add_rows = add_data.values() if isinstance(add_data, dict) else (add_data if isinstance(add_data, list) else [])
        matched = [r for r in add_rows if isinstance(r, dict) and str(r.get("id")) == sid_str
                   and str(r.get("rank")) == str(addition_rank)]
        if len(matched) != 1 or row.get("type") not in ("hp", "mp"):
            raise XianError(f"无法唯一确定技能 {skill_id} 仙界进阶 {addition_rank} 阶的倍率。研习请用 research training。")
        field = f"{row['type']}_attack_scale"
        if type(matched[0].get(field)) not in (float, int):
            raise XianError(f"仙界进阶记录缺少有效的 {field}。")
        addition_bonus = matched[0][field]

    atten_map: dict[int, float] = {}
    atten_file = _find_table_file(tables_dir, "skill_attenuation") if user_rank is not None else None
    if atten_file is not None:
        att_payload = json.loads(atten_file.read_text(encoding="utf-8"))
        att_data = att_payload.get("data") if isinstance(att_payload, dict) and "data" in att_payload else att_payload
        if isinstance(att_data, dict):
            for k, v in att_data.items():
                if isinstance(v, dict) and "atten_coef" in v:
                    atten_map[int(v.get("level_diff", k))] = float(v["atten_coef"])

    s_rank = int(row.get("rank") or 1)
    no_atten = bool(row.get("no_attenuation")) or (
        isinstance(row.get("dbase"), dict) and bool(row["dbase"].get("no_attenuation"))
    )
    if user_rank is not None and not no_atten:
        atten_coef = skill_atten(int(user_rank), s_rank, atten_map=atten_map or None)
    else:
        atten_coef = 1.0

    pre_atten_scale = linear_scale + milestone_bonus + addition_bonus
    final_scale = pre_atten_scale * atten_coef
    sources = [{"kind": "table", "file": skill_file.name, "key": sid_str}]
    if curve_file:
        sources.append({"kind": "table", "file": curve_file.name, "level": lv, "column": atk_scale})
    if add_file is not None and addition_rank > 0:
        sources.append({"kind": "table", "file": add_file.name, "id": sid_int, "addition_rank": addition_rank})
    if atten_file is not None and user_rank is not None:
        sources.append({"kind": "table", "file": atten_file.name, "level_diff": max(0, int(user_rank) - s_rank)})

    return {
        "skill_id": sid_int if sid_int is not None else sid_str,
        "name": row.get("name"),
        "damage_type": row.get("type"),
        "skill_classify_type": row.get("skill_classify_type") or row.get("classify"),
        "skill_rank": s_rank,
        "skill_level": lv,
        "addition_rank": int(addition_rank),
        "user_rank": int(user_rank) if user_rank is not None else None,
        "as_base": round(as_base, 6),
        "as_grow": round(as_grow, 6),
        "linear_scale": round(linear_scale, 6),
        "milestone_bonus": round(milestone_bonus, 6),
        "milestones_hit": milestones_hit,
        "addition_bonus": round(addition_bonus, 6),
        "scope": "不含研习。level_attack_scale 按已达等级累加属于模型假设，须核对当前版本实际调用路径。",
        "pre_attenuation_scale": round(pre_atten_scale, 6),
        "attenuation_exempt": no_atten,
        "attenuation_coef": round(atten_coef, 6),
        "final_skill_scale": round(final_scale, 6),
        "sources": sources,
    }


def _setting(node):
    if isinstance(node, dict) and "value" in node:
        return node["value"]
    return node


def coefs_from_table(path: Path) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return {"loaded": False, "evidence": EVIDENCE}
    coefs = {}
    mapping = {
        "hp_hitrate_coefficient_m": "hit_m",
        "hp_hitrate_coefficient_n": "hit_n",
        "hitrate_range": "hit_range",
        "crit_coefficient_p": "crit_p",
        "crit_coefficient_q": "crit_q",
        "crit_range": "crit_range",
        "crit_damage_base": "crit_damage_base",
    }
    for source, target in mapping.items():
        if source in data:
            coefs[target] = _setting(data[source])
    dim = _setting(data.get("hp_defense_dim_coefficient"))
    ex = _setting(data.get("hp_defense_ex_coefficient"))
    if isinstance(dim, dict):
        coefs["dim_rate"] = dim.get("rate", DIM_RATE)
        coefs["dim_limit"] = dim.get("limit", DIM_LIMIT)
    if isinstance(ex, dict):
        coefs["ex_rate"] = ex.get("rate", EX_RATE)
        coefs["ex_prob"] = ex.get("prob", EX_PROB)
        coefs["ex_limit"] = ex.get("limit", EX_LIMIT)
    return {"loaded": bool(coefs), "path": str(path), "coefs": coefs, "evidence": "local_table" if coefs else EVIDENCE}


def evaluate(values: dict, coefs: dict | None = None) -> dict:
    coefs = coefs or {}
    hit = hit_rate(
        values.get("hitrate") or 0,
        values.get("dodge") or 0,
        coefs.get("hit_m", HIT_M),
        coefs.get("hit_n", HIT_N),
        tuple(coefs.get("hit_range", HIT_RANGE)),
    )
    crit = crit_rate(
        values.get("crit") or 0,
        values.get("crit_resist") or 0,
        coefs.get("crit_p", CRIT_P),
        coefs.get("crit_q", CRIT_Q),
        tuple(coefs.get("crit_range", CRIT_RANGE)),
    )
    pierced = pierce(
        values.get("my_dim") or 0,
        values.get("op_dim") or 0,
        coefs.get("dim_rate", DIM_RATE),
        coefs.get("dim_limit", DIM_LIMIT),
    )
    blocked, blocked_expected = block(
        values.get("my_ex") or 0,
        values.get("op_ex") or 0,
        coefs.get("ex_rate", EX_RATE),
        coefs.get("ex_prob", EX_PROB),
        coefs.get("ex_limit", EX_LIMIT),
    )
    crit_damage = float(values.get("crit_damage") if values.get("crit_damage") is not None else CRIT_DMG_BASE)
    effective_crit = max(100.0, crit_damage - float(values.get("op_crit_defense") or 0))
    has_atk_def = values.get("attack") is not None and values.get("defense") is not None
    result = {
        "evidence": "local_table" if coefs else EVIDENCE,
        "model_scope": "full_damage_pipeline" if has_atk_def else "rates_only",
        "limitation": (
            "本计算基于客户端配置公式（含攻防二次曲线+30%保底、独立分类增减伤乘区与命中/会心/格挡期望），不代表服务器隐藏实时状态结算。"
            if has_atk_def
            else "这是客户端配置里的单项比率换算（命中率/会心率/破防/格挡/韧性），不是服务器最终伤害结算。"
            "未传入攻击/防御与分类增减伤面板时，不包含攻防二次曲线（含 30% 保底）及 12 独立技能分类增减伤乘区。"
        ),
        "hit_rate_percent": hit,
        "crit_rate_percent": crit,
        "pierce_percent": pierced,
        "block_percent": blocked,
        "block_expected_percent": blocked_expected,
        "effective_crit_damage_percent": effective_crit,
        "attack_random_percent": list(ATTACK_RANDOM),
        "heartbeat_seconds": HEARTBEAT,
    }

    skill_assembly = None
    if values.get("tables_dir") and values.get("skill_id") is not None:
        skill_assembly = assemble_skill_multiplier(
            Path(values["tables_dir"]),
            values["skill_id"],
            skill_level=int(values.get("skill_level") or 1),
            addition_rank=int(values.get("addition_rank") or 0),
            user_rank=int(values["user_rank"]) if values.get("user_rank") is not None else None,
        )
        result["skill_assembly"] = skill_assembly
        result["skill_scale"] = skill_assembly["pre_attenuation_scale"]
        result["skill_attenuation"] = skill_assembly["attenuation_coef"]
    else:
        if values.get("user_rank") and values.get("skill_rank"):
            result["skill_attenuation"] = skill_atten(int(values["user_rank"]), int(values["skill_rank"]))
        if values.get("as_base") is not None:
            scale = float(values["as_base"]) + (int(values.get("skill_level") or 1) - 1) * float(values.get("as_grow") or 0)
            result["skill_scale"] = scale

    if values.get("endurance"):
        result["endurance_reduce_percent"] = endurance_reduce(float(values["endurance"]), int(values.get("layers") or 1))

    if has_atk_def:
        quad = quadratic_base_damage(
            float(values["attack"]),
            float(values["defense"]),
            pierce_percent=pierced,
        )
        skill_mult = (
            skill_assembly["final_skill_scale"]
            if skill_assembly is not None
            else float(result.get("skill_scale") or values.get("skill_multiplier") or 1.0)
            * float(result.get("skill_attenuation") or 1.0)
        )
        # General physical/magic damage bonus vs reduction zone
        dmg_bonus = float(values.get("dmg_bonus_percent") or 0.0)
        op_dmg_reduce = float(values.get("op_dmg_reduce_percent") or 0.0)
        general_zone = max(0.20, 1.0 + (dmg_bonus - op_dmg_reduce) / 100.0)

        # Do not invent `shentong` when the skill row has an empty classify or the caller omitted it.
        raw_cls = values.get("classify_type")
        if not raw_cls and skill_assembly:
            raw_cls = skill_assembly.get("skill_classify_type")
        cls_type = str(raw_cls).strip() if raw_cls else ""
        cls_bonus = float(values.get("classify_bonus_percent") or 0.0)
        op_cls_reduce = float(values.get("op_classify_reduce_percent") or 0.0)
        if cls_type:
            classify_zone = max(0.20, 1.0 + (cls_bonus - op_cls_reduce) / 100.0)
        else:
            cls_type = "unknown"
            classify_zone = 1.0

        # Final damage amplification zone (最终增伤 / 最终减伤)
        final_bonus = float(values.get("final_bonus_percent") or 0.0)
        op_final_reduce = float(values.get("op_final_reduce_percent") or 0.0)
        final_zone = max(0.20, 1.0 + (final_bonus - op_final_reduce) / 100.0)

        non_crit_hit = quad["base_damage"] * skill_mult * general_zone * classify_zone * final_zone
        crit_prob = (crit / 100.0) if crit is not None else 0.0
        hit_prob = (hit / 100.0) if hit is not None else 1.0
        crit_factor = 1.0 + crit_prob * (effective_crit / 100.0 - 1.0)
        block_factor = 1.0 - (blocked_expected / 100.0)
        expected_on_hit = non_crit_hit * crit_factor * block_factor
        expected_per_cast = expected_on_hit * hit_prob

        result["damage_pipeline"] = {
            "quadratic": quad,
            "skill_final_multiplier": round(skill_mult, 6),
            "general_dmg_zone": round(general_zone, 6),
            "classify_type": cls_type,
            "classify_dmg_zone": round(classify_zone, 6),
            "final_dmg_zone": round(final_zone, 6),
            "non_crit_hit_damage": round(non_crit_hit, 4),
            "crit_hit_damage": round(non_crit_hit * (effective_crit / 100.0), 4),
            "expected_damage_given_hit": round(expected_on_hit, 4),
            "expected_damage_per_cast": round(expected_per_cast, 4),
        }

    loaded_bits = int(bool(coefs)) + int(skill_assembly is not None)
    result["experimental"] = True
    result["evidence_class"] = {
        "rate_coefficients": "A" if coefs else "builtin_default",
        "quadratic_floor_and_multiplier_product": "D",
        "note": "期望伤害是实验估算，不是服务端结算，也不是客户端 receive_damage 里重新计算的结果。",
    }
    result["credibility"] = build_credibility(
        data_completeness="partial" if loaded_bits else "defaults_only",
        evidence_sources=(skill_assembly["sources"] if skill_assembly else []),
        verified_facts=(
            ["本次调用读到了本地技能表或调用方传入的系数表。"]
            if loaded_bits
            else []
        ),
        model_assumptions=[
            "命中、会心、破防、格挡的代数形式使用 calc.lua 里能读到的系数名；系数未传入时用工具内置默认值。",
            "二次攻防主干、30% 保底，以及通用/分类/最终三层相乘，是研究模型。客户端 receive_damage 收到的是已经算好的伤害数字，本函数不能代替服务端结算。",
            "未识别 skill_classify_type 时分类乘区保持 1，不默认套用神通增伤。",
            "期望伤害把命中、会心和格挡按独立概率相乘，不含技能段数、目标选择和隐藏上限。",
        ],
    )
    return result


def compare_builds(base_values: dict, candidate_values: dict, coefs: dict | None = None) -> dict:
    """Compare expected damage between a baseline panel and a modified candidate panel."""
    merged_cand = {**base_values, **candidate_values}
    base_res = evaluate(base_values, coefs=coefs)
    cand_res = evaluate(merged_cand, coefs=coefs)
    base_pipe = base_res.get("damage_pipeline")
    cand_pipe = cand_res.get("damage_pipeline")
    if not base_pipe or not cand_pipe:
        raise XianError("边际方案对比需要提供基础面板的 attack 与对手 defense 参数")
    b_exp = base_pipe["expected_damage_per_cast"]
    c_exp = cand_pipe["expected_damage_per_cast"]
    delta = c_exp - b_exp
    pct = (delta / b_exp * 100.0) if b_exp > 0 else 0.0
    return {
        "baseline_expected_damage": b_exp,
        "candidate_expected_damage": c_exp,
        "delta_damage": round(delta, 4),
        "marginal_gain_percent": round(pct, 4),
        "baseline": base_res,
        "candidate": cand_res,
    }


def load_coef_note(path: Path | None) -> dict:
    if not path or not Path(path).is_file():
        return {"loaded": False, "evidence": EVIDENCE}
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    text = json.dumps(payload, ensure_ascii=False)
    keys = [
        "hp_hitrate_coefficient_m",
        "crit_coefficient_p",
        "crit_coefficient_q",
        "crit_range",
        "hitrate_range",
    ]
    present = [key for key in keys if key in text]
    return {"loaded": True, "path": str(path), "present_keys": present, "evidence": "local_table" if present else EVIDENCE}
