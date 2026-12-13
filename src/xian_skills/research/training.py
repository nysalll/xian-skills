"""Compare skill training levels from one local export, independently of combat models."""

from collections import Counter
from math import isfinite
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.research.pvp import _find_table_file
from xian_skills.query.engine import _table_payload


def _scale(row, key):
    value = row.get(key)
    if type(value) not in (float, int) or not isfinite(value):
        raise XianError(f"研习等级 {row.get('level')} 的 {key} 缺失或格式未知，请核对原表。")
    return value


def training_steps(rows, skill_id: int, skill_type: str, through: int) -> list[dict]:
    """Current level's type-specific scale plus the last unlocked node, not a running sum."""
    if skill_type not in ("hp", "mp"):
        raise XianError(f"技能类型 {skill_type!r} 无法确定研习倍率列，请核对该版本的读取函数。")
    field = f"{skill_type}_attack_scale"
    levels = {}
    for row in rows:
        if not isinstance(row, dict) or str(row.get("skill_id")) != str(skill_id):
            continue
        level = row.get("level")
        if type(level) is not int or level < 1:
            raise XianError(f"技能 {skill_id} 的研习等级格式未知。")
        if level in levels and levels[level] != row:
            raise XianError(f"技能 {skill_id} 的研习等级 {level} 有冲突记录。")
        levels[level] = row
    result = []
    node_level, node_bonus, previous = None, 0, 0
    for level in range(1, through + 1):
        row = levels.get(level)
        if row is None:
            raise XianError(f"找不到技能 {skill_id} 研习 {level} 级，请检查上限、分片或版本。")
        if type(row.get("is_node", False)) is not bool:
            raise XianError(f"研习 {level} 级的 is_node 格式未知。")
        if row.get("is_node"):
            node_level = level
            node_bonus = _scale(row, "attack_scale")
        component = _scale(row, field)
        total = component + node_bonus
        result.append(
            {
                "level": level,
                "field": field,
                "component": component,
                "node_level": node_level,
                "node_bonus": node_bonus,
                "training_bonus": round(total, 9),
                "gain": round(total - previous, 9),
                "skill_level_require": row.get("skill_level_require"),
                "cost": row.get("cost"),
                "has_status": bool(row.get("apply_status")),
            }
        )
        previous = total
    return result


def compare_training(tables: Path, skill_id: int, start: int, end: int) -> dict:
    if not 0 <= start < end:
        raise XianError("研习区间应满足 0 ≤ 当前等级 < 目标等级。")
    skill_file = _find_table_file(tables, "skill")
    training_file = _find_table_file(tables, "skill_training")
    if not skill_file or not training_file:
        raise XianError("需要同一份导表目录中的 skill 和 skill_training。")
    if skill_file.parent != training_file.parent:
        raise XianError("skill 和 skill_training 位于不同的导表子目录，请核对版本后使用同一份导表。")
    try:
        skills = _table_payload(skill_file)
        rows = _table_payload(training_file)
    except (OSError, ValueError) as exc:
        raise XianError(f"无法读取神通或研习表：{exc}") from exc
    skill = skills.get(str(skill_id)) if isinstance(skills, dict) else None
    if not isinstance(skill, dict) or str(skill.get("skill_id", skill_id)) != str(skill_id):
        raise XianError(f"请核对 skill 表中神通的技能 ID：{skill_id}。")
    if not isinstance(rows, (dict, list)):
        raise XianError("skill_training 表结构未知。")
    steps = training_steps(
        rows.values() if isinstance(rows, dict) else rows, skill_id, skill.get("type"), end
    )
    baseline = steps[start - 1]["training_bonus"] if start else 0
    changes = steps[start:]
    costs = Counter()
    unknown_cost = []
    for step in changes:
        items = step["cost"]
        if (
            not isinstance(items, list)
            or not items
            or not all(
                isinstance(item, dict)
                and type(item.get("class_id")) is int
                and type(item.get("amount")) is int
                and item["amount"] >= 0
                for item in items
            )
        ):
            unknown_cost.append(step["level"])
            continue
        for item in items:
            costs[str(item["class_id"])] += item["amount"]
    return {
        "skill_id": skill_id,
        "name": skill.get("name"),
        "from_level": start,
        "to_level": end,
        "before": baseline,
        "after": changes[-1]["training_bonus"],
        "gain": round(changes[-1]["training_bonus"] - baseline, 9),
        "steps": changes,
        "cost_by_item": None if unknown_cost else dict(costs),
        "unknown_cost_levels": unknown_cost,
        "sources": [skill_file.name, training_file.name],
        "scope": "只算研习对倍率的增量。按当前等级对应列加最近节点复算，需与本版客户端读取函数核对。"
        "状态效果、仙界进阶与实战伤害另算。",
    }


def format_training(report: dict) -> str:
    lines = [
        f"{report['name'] or report['skill_id']} · 研习 {report['from_level']} → {report['to_level']} 级"
        f"：倍率加成 {report['before']} → {report['after']}（{report['gain']:+}）"
    ]
    for step in report["steps"]:
        node = f"{step['node_level']} 级节点 {step['node_bonus']}" if step["node_level"] else "无节点"
        requirement = step["skill_level_require"]
        gate = f"需神通 {requirement} 级" if requirement is not None else "神通等级要求未知"
        cost = (
            "消耗待核对"
            if step["level"] in report["unknown_cost_levels"]
            else "、".join(f"道具 {item['class_id']} × {item['amount']}" for item in step["cost"])
        )
        status = "另有状态效果需单查。" if step["has_status"] else ""
        lines.append(
            f"{step['level']} 级：{gate}，{cost}；{step['field']} {step['component']}，"
            f"{node}，本级变化 {step['gain']:+}。{status}"
        )
    if report["unknown_cost_levels"]:
        lines.append(f"消耗未能完整解析：{report['unknown_cost_levels']} 级。")
    else:
        lines.append("消耗：" + "、".join(f"道具 {k} × {v}" for k, v in report["cost_by_item"].items()))
    lines.append(report["scope"])
    return "\n".join(lines)
