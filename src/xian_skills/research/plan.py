"""Generate executable, Multi-layer research plans and isolated study workspaces."""

from __future__ import annotations

import json
import re
from pathlib import Path

from xian_skills.query.ask import _terms
from xian_skills.version import __version__

SECTIONS = ("已确认事实", "有证据支持的推断", "待验证假设", "当前无法判断")


def consumer_terms(question: str) -> list[str]:
    """Starting points to verify in the selected build, never proof of a rule."""
    hints = (
        (("研习",), ("get_trainable_skill_attack_scale", "calc_skill_attack", "skill_training")),
        (("仙界进阶", "神通进阶"), ("skill_addition_config", "xian_addition_type")),
        (("功法",), ("inner_skill_bonus", "inner_skill_levels")),
        (("神霄龙界", "天罚"), ("thunder_skill", "thunder_mark_status", "skill_benyuan_dragon_thunder")),
        (("灵画", "点睛"), ("dress_common_bodydraw_red", "common_bodydraw_new", "switch_bodydraw_common", "common_bodydraw_switch_item")),
        (("心魔",), ("in_demon_punish", "in_demon", "pvp_demon_limit")),
        (("引魔香",), ("kill_yinmo_monster", "kill_yinmo_probablity")),
        (("刷怪", "刷新间隔"), ("temple_refresh_new", "refresh_interval")),
        (("仙藏",), ("xian_zang", "guarantee_slot")),
    )
    return list(dict.fromkeys(term for words, terms in hints if any(w in question for w in words) for term in terms))


def plan(
    question: str,
    *,
    index_dir: str = "<索引目录>",
    tables_dir: str = "<导表目录>",
    lua_dir: str = "<反编译Lua目录>",
    catalog_path: str = "<catalog目录>",
) -> dict:
    text = question or ""
    lowered = text.lower()
    literals, topic_tokens = _terms(text)
    readers = consumer_terms(text)

    steps = [
        {"command": "xian status --no-device", "why": "先确认本地仓库快照、反编译器与索引状态，不假设前置产物已就绪。"},
    ]
    tags: list[str] = []

    if any(word in text for word in ("秘境", "会抗", "怪物气血", "诱妖", "引魔香", "刷怪")):
        tags.append("mijing")
        if any(word in text for word in ("引魔香", "上限", "刷怪", "效率", "模型")):
            steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "在目录索引中定位秘境/引魔香/刷怪相关配置表（如 temple、calc、item、helper_tip）。"})
            if "引魔香" in text:
                steps.append({"command": f'xian search --root "{lua_dir}" --q kill_yinmo_monster', "why": "分别核对额外刷新机会、触发概率与频次限制。"})
        if any(word in text for word in ("会抗", "怪物气血", "反推", "暴击")):
            steps.append({"command": f"xian research mijing --jsonl <你的秘境cap.jsonl> --tables {tables_dir}", "why": "结合导出的 skill 表仅过滤神通命中，按怪物档位科学反推气血、会抗及安全上界。"})

    if "研习" in text:
        tags.append("training")
        steps.extend([
            {"command": f'xian query --catalog "{catalog_path}" --q "<神通名>"', "why": "先核对技能 ID、职业与攻法类型。"},
            {"command": f'xian query --index "{index_dir}" --kind func --q get_trainable_skill_attack_scale',
             "why": "核对当前版本研习读哪一列、普通级与节点如何取值；另查 calc_skill_attack 的调用位置。"},
            {"command": f'xian research training --tables "{tables_dir}" --skill-id <ID> --from-level <当前研习级> --to-level <目标研习级>',
             "why": "比较节点前后每一级的消耗和倍率变化，另看附加状态、神通等级要求与仙界进阶。"},
        ])
    scope_question = any(word in text for word in ("词条", "本命", "铸宝", "法宝", "生不生效", "生效", "小世界", "投影", "仙术", "灵域", "领域", "天罚", "神霄龙界", "增伤", "减伤"))
    if any(word in lowered for word in ("命中率", "会心", "破防", "格挡", "pvp", "切磋")):
        tags.append("pvp")
        steps.append({"command": f"xian query --index {index_dir} --kind table --q calc", "why": "在已导出的配置索引里核对全局战斗系数表 calc.lua.json。"})
        steps.append({"command": f"xian query --index {index_dir} --kind table --q skill", "why": "核对神通表 skill.lua.json、加成表 skill_addition_config 与状态表 status。"})
        steps.append({"command": "xian research pvp --hitrate <数值> --dodge <数值> --crit <数值> --crit-resist <数值>", "why": "代入客户端配置系数复核比率与乘区，并明确区分客户端面板换算与服务器结算。"})
        probe_word = literals[0] if literals else (topic_tokens[0] if topic_tokens else "desc_mgr")
        steps.append({"command": f"xian search --root {lua_dir} --q \"{probe_word}\"", "why": "定位客户端 UI 面板换算或技能描述生成代码（如 combat_capacity_new / desc_mgr）。"})

    elif "研习" not in text and not scope_question and any(word in text for word in ("神通", "仙界进阶", "倍率", "伤害")):
        tags.append("skill")
        steps.append({"command": f'xian query --catalog "{catalog_path}" --q "<技能名>"', "why": "先查技能 ID、子技能、状态与倍率曲线；区分等级成长、仙界进阶和研习。"})

    if scope_question:
        tags.append("affix_scope")
        steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "定位词条表 affix、属性表 attrib、说明表 helper_tip 与对应系统配置表。"})
        steps.append({"command": f"xian query --tables-dir {tables_dir} --link <词条或属性ID> --link-mode semantic", "why": "沿词条 ID -> 属性键 -> 生效系统与 helper_tip 说明做跨表四步证据链追踪。"})
        if "天罚" in text or "神霄龙界" in text:
            steps.append({"command": f'xian query --catalog "{catalog_path}" --q 神霄龙界', "why": "从 style_args.thunder_skill 追到追击技能，分别查触发者、伤害归属与专属说明。只有文案时不要推定乘区顺序。"})

    if any(word in text for word in ("古宝", "升星", "注灵", "仙友", "好感", "功法", "心法", "道宝", "灵兽", "丹药", "性价比")):
        tags.append("progression")
        steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "定位对应养成系统的基础表、等级消耗表与属性表（如 gubao_levels/gubao_upgrade、celebrity_levels、inner_skill）。"})
        for tok in topic_tokens[:2]:
            steps.append({"command": f"xian query --index {index_dir} --kind table --q {tok}", "why": f"列出 `{tok}` 系列全部主表与分片表结构，核对逐级消耗与属性增量字段。"})

    if any(word in text for word in ("活动", "奖励", "兑换", "礼包", "转盘", "抽奖", "保底", "仙藏")):
        tags.append("events")
        steps.append({"command": f"xian events analyze --tables {tables_dir}", "why": "联动 reward_part* 与 item 表展开外键奖励组，区分必得/概率期望/自选互斥与触发门槛。"})

    if any(word in text for word in ("更新", "版本", "差异", "证道", "热更")):
        tags.append("updates")
        steps.append({"command": "xian updates records --left <旧导表> --right <新导表> --relation <比较关系>",
                      "why": "核对两份快照的时间跨度与渠道，按主键合并分片后区分搬表和数值变化。"})
        steps.append({"command": "xian updates logic-diff --left <旧源码> --right <新源码>",
                      "why": "即使阈值没改，也要看读取函数的调用条件。只有配置时不能排除逻辑变化。"})

    if any(word in lowered for word in ("抓包", "协议", "上行", "pcap", "jsonl")):
        tags.append("capture")
        steps.append({"command": "xian capture start --session <会话名> --yes", "why": "仅在获得你本人确认后采集你自己的模拟器会话。"})

    if not tags:
        tags.append("explore")
        steps.append({"command": f'xian query --catalog "{catalog_path}" --q "{text}"', "why": "按玩家用词查名称与候选配置，核对同名记录和分片。"})
        if not readers and literals:
            steps.append({"command": f'xian search --root "{lua_dir}" --q "{literals[0]}"', "why": "查显示文案，再用对应的内部键找引用。"})

    if readers and "training" not in tags:
        steps.append({"command": f'xian search --root "{lua_dir}" --regex --q "{"|".join(readers)}"',
                      "why": "核对业务函数与调用条件，分开看展示、按钮、属性计算和实际结果。未命中时检查改名或未导出的逻辑。"})

    return {
        "question": text,
        "scope": "仅检索计划，尚未核实任何规则。使用 research run --brief 核对索引和代码线索。",
        "tags": tags,
        "topic_tokens": topic_tokens,
        "consumer_terms": readers,
        "literals": literals,
        "steps": steps,
        "must_separate": list(SECTIONS),
        "unknown_until_proven": [
            "当前入口是否可达、最终选用哪张表、角色状态或活动期次是否满足条件",
            "未检索到的字段是否已废弃，界面值、默认值是否被后续下发覆盖",
            "未出现在客户端配置与 Lua 代码中的纯服务端结算顺序、隐藏保底分支与在线热控开关",
        ],
    }


def init_script(root: Path, name: str) -> dict:
    safe = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]", "_", name).strip("_") or "study"
    dest = Path(root) / safe
    dest.mkdir(parents=True, exist_ok=True)
    templates = {
        "inputs.json": json.dumps(
            {"tool_version": __version__, "inputs": [], "note": "只记录路径和版本，不复制账号数据。"},
            ensure_ascii=False, indent=2,
        ) + "\n",
        "study.py": (
            "# 只读输入，结果写到本目录的 outputs/。\n"
            "import json\nfrom pathlib import Path\n\n"
            "ROOT = Path(__file__).resolve().parent\n"
            "inputs = json.loads((ROOT / 'inputs.json').read_text(encoding='utf-8'))\n"
            "(ROOT / 'outputs').mkdir(exist_ok=True)\n"
        ),
        "RESULT.md": f"# {safe}\n\n结论与依据：\n\n复算所需的版本、输入和命令：\n",
    }
    kept = []
    for filename, text in templates.items():
        try:
            with (dest / filename).open("x", encoding="utf-8") as handle:
                handle.write(text)
        except FileExistsError:
            kept.append(filename)
    (dest / "outputs").mkdir(exist_ok=True)
    return {"dir": str(dest), "preserved": kept}
