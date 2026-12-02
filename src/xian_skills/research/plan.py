"""Generate executable, Multi-layer research plans and isolated study workspaces."""

from __future__ import annotations

import json
import re
from pathlib import Path

from xian_skills.query.ask import _terms
from xian_skills.version import __version__

SECTIONS = ("已确认事实", "有证据支持的推断", "待验证假设", "当前无法判断")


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

    steps = [
        {"command": "xian status --no-device", "why": "先确认本地仓库快照、反编译器与索引状态，不假设前置产物已就绪。"},
    ]
    tags: list[str] = []

    if any(word in text for word in ("秘境", "会抗", "怪物气血", "诱妖", "引魔香", "刷怪")):
        tags.append("mijing")
        if any(word in text for word in ("引魔香", "上限", "刷怪", "效率", "模型")):
            steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "在目录索引中定位秘境/引魔香/刷怪相关配置表（如 temple、calc、item、helper_tip）。"})
            steps.append({"command": f"xian search --root {lua_dir} --q 引魔", "why": "在反编译业务代码与规则说明中核对引魔香生效机制与频次限制。"})
        if any(word in text for word in ("会抗", "怪物气血", "反推", "暴击")):
            steps.append({"command": f"xian research mijing --jsonl <你的秘境cap.jsonl> --tables {tables_dir}", "why": "结合导出的 skill 表仅过滤神通命中，按怪物档位科学反推气血、会抗及安全上界。"})

    if any(word in text for word in ("命中", "会心", "破防", "格挡", "PVP", "pvp", "切磋", "神通", "伤害", "倍率")):
        tags.append("pvp")
        steps.append({"command": f"xian query --index {index_dir} --kind table --q calc", "why": "在已导出的配置索引里核对全局战斗系数表 calc.lua.json。"})
        steps.append({"command": f"xian query --index {index_dir} --kind table --q skill", "why": "核对神通表 skill.lua.json、加成表 skill_addition_config 与状态表 status。"})
        steps.append({"command": "xian research pvp --hitrate <数值> --dodge <数值> --crit <数值> --crit-resist <数值>", "why": "代入客户端配置系数复核比率与乘区，并明确区分客户端面板换算与服务器结算。"})
        probe_word = literals[0] if literals else (topic_tokens[0] if topic_tokens else "desc_mgr")
        steps.append({"command": f"xian search --root {lua_dir} --q \"{probe_word}\"", "why": "定位客户端 UI 面板换算或技能描述生成代码（如 combat_capacity_new / desc_mgr）。"})

    if any(word in text for word in ("词条", "本命", "铸宝", "法宝", "生不生效", "生效", "小世界", "投影", "仙术", "灵域", "领域")):
        tags.append("affix_scope")
        steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "定位词条表 affix、属性表 attrib、说明表 helper_tip 与对应系统配置表。"})
        steps.append({"command": f"xian query --tables-dir {tables_dir} --link <词条或属性ID> --link-mode semantic", "why": "沿词条 ID -> 属性键 -> 生效系统与 helper_tip 说明做跨表四步证据链追踪。"})
        steps.append({"command": f"xian search --root {lua_dir} --q \"helper_tip\"", "why": "核对客户端问号说明与属性汇总管理器对该属性生效范围的明文约定。"})

    if any(word in text for word in ("古宝", "升星", "注灵", "仙友", "好感", "功法", "心法", "道宝", "灵兽", "丹药", "性价比")):
        tags.append("progression")
        steps.append({"command": f"xian query --catalog {catalog_path} --q \"{text}\"", "why": "定位对应养成系统的基础表、等级消耗表与属性表（如 gubao_levels/gubao_upgrade、celebrity_levels、inner_skill）。"})
        for tok in topic_tokens[:2]:
            steps.append({"command": f"xian query --index {index_dir} --kind table --q {tok}", "why": f"列出 `{tok}` 系列全部主表与分片表结构，核对逐级消耗与属性增量字段。"})

    if any(word in text for word in ("活动", "奖励", "兑换", "月活动", "消耗", "礼包", "转盘", "抽奖", "保底", "仙藏")):
        tags.append("events")
        steps.append({"command": f"xian events analyze --tables {tables_dir}", "why": "联动 reward_part* 与 item 表展开外键奖励组，区分必得/概率期望/自选互斥与触发门槛。"})

    if any(word in text for word in ("更新", "版本", "差异", "证道", "热更")):
        tags.append("updates")
        steps.append({"command": "xian updates report --left <旧版工作区或导表> --right <新版工作区或导表> --output <更新报告.md>", "why": "执行后缀漂移配对、分片合表对比与非配置 Lua 逻辑代码 diff。"})

    if any(word in lowered for word in ("抓包", "协议", "上行", "pcap", "jsonl")):
        tags.append("capture")
        steps.append({"command": "xian capture start --session <会话名> --yes", "why": "仅在获得你本人确认后采集你自己的模拟器会话。"})

    if not tags:
        tags.append("explore")
        kw = literals[0] if literals else (topic_tokens[0] if topic_tokens else "item")
        steps.append({"command": f"xian query --index {index_dir} --kind table --q {kw}", "why": "先在配置索引里定位候选表与字段，再决定后续深挖路径。"})
        steps.append({"command": f"xian search --root {lua_dir} --q \"{kw}\"", "why": "在反编译 Lua 代码与文案中检索对应术语。"})

    steps.append(
        {
            "command": "xian research init-script --name <专题名>",
            "why": "需要针对当前问题做批量统计或边际模型计算时，在独立研究目录编写可复现脚本，绝不修改原始快照。",
        }
    )

    return {
        "question": text,
        "tags": tags,
        "topic_tokens": topic_tokens,
        "literals": literals,
        "steps": steps,
        "must_separate": list(SECTIONS),
        "unknown_until_proven": [
            "未出现在客户端配置与 Lua 代码中的纯服务端结算顺序、隐藏保底分支与在线热控开关",
        ],
    }


def init_script(root: Path, name: str) -> dict:
    safe = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]", "_", name).strip("_") or "study"
    dest = Path(root) / safe
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "inputs.json").write_text(
        json.dumps({"tool_version": __version__, "inputs": [], "note": "只记录路径和版本，不复制账号数据。"}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (dest / "study.py").write_text(
        "# 临时研究脚本。只读输入，结果写到本目录的 outputs/。\n"
        "import json\nfrom pathlib import Path\n\n"
        "ROOT = Path(__file__).resolve().parent\n"
        "inputs = json.loads((ROOT / 'inputs.json').read_text(encoding='utf-8'))\n"
        "(ROOT / 'outputs').mkdir(exist_ok=True)\n",
        encoding="utf-8",
    )
    (dest / "RESULT.md").write_text(
        f"# {safe}\n\n"
        "## 已确认事实\n\n-\n\n"
        "## 有证据支持的推断\n\n-\n\n"
        "## 待验证假设\n\n-\n\n"
        "## 当前无法判断\n\n-\n\n"
        "## 复现\n\n- 输入版本：\n- 命令：\n",
        encoding="utf-8",
    )
    (dest / "outputs").mkdir(exist_ok=True)
    return {"dir": str(dest)}
