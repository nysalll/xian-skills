"""Execute an evidence-collecting research pass over exported tables, cross-table links, and Lua code."""

from __future__ import annotations

import json
import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.query.ask import ask, link_id, load_catalog
from xian_skills.query.engine import search_text
from xian_skills.research.plan import SECTIONS, plan
from xian_skills.updates.records import same_channel_history
from xian_skills.version import __version__


def _sample_table_records(table_path: Path, literals: list[str], max_samples: int = 5) -> dict:
    """Read an actual exported `.json` table to extract real matching rows or representative schema rows."""
    if not table_path.is_file():
        return {"readable": False, "matched_rows": [], "sample_rows": []}
    try:
        payload = json.loads(table_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"readable": False, "matched_rows": [], "sample_rows": []}

    data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
    if isinstance(data, dict):
        items = list(data.items())
    elif isinstance(data, list):
        items = [(str(idx), row) for idx, row in enumerate(data)]
    else:
        return {"readable": True, "matched_rows": [], "sample_rows": []}

    matched_rows = []
    sample_rows = []
    for key, row in items:
        if len(sample_rows) < 2:
            sample_rows.append({"id": str(key), "row": _compact_obj(row)})
        if literals:
            blob = json.dumps(row, ensure_ascii=False)
            if any(lit in blob for lit in literals):
                matched_rows.append({"id": str(key), "row": _compact_obj(row)})
                if len(matched_rows) >= max_samples:
                    break
    return {
        "readable": True,
        "entries": len(items),
        "data_status": payload.get("data_status") if isinstance(payload, dict) else None,
        "matched_rows": matched_rows,
        "sample_rows": sample_rows,
    }


def _compact_obj(obj: object, max_str: int = 160) -> object:
    if isinstance(obj, dict):
        out = {}
        for idx, (k, v) in enumerate(obj.items()):
            if idx >= 16:
                out["_more_fields"] = len(obj) - 16
                break
            out[str(k)] = _compact_obj(v, max_str=max_str)
        return out
    if isinstance(obj, list):
        trimmed = [_compact_obj(x, max_str=max_str) for x in obj[:8]]
        if len(obj) > 8:
            trimmed.append(f"...(+{len(obj) - 8})")
        return trimmed
    if isinstance(obj, str) and len(obj) > max_str:
        return obj[:max_str] + "…"
    return obj


def _infer_sibling_dirs(catalog: dict, catalog_path: Path) -> tuple[Path | None, Path | None, Path | None]:
    tables_dir = Path(catalog["tables_dir"]) if catalog.get("tables_dir") and Path(catalog["tables_dir"]).is_dir() else None
    cat_base = Path(catalog_path) if Path(catalog_path).is_dir() else Path(catalog_path).parent
    ws_root = tables_dir.parent if tables_dir is not None else cat_base.parent
    index_dir = (ws_root / "index") if (ws_root / "index").is_dir() else (cat_base if (cat_base / "master_index.json").is_file() else None)
    lua_dir = (ws_root / "src") if (ws_root / "src").is_dir() else None
    return tables_dir, index_dir, lua_dir


def run_question(
    question: str,
    catalog_path: Path,
    out_dir: Path,
    history: list[dict] | None = None,
    *,
    lua_root: Path | None = None,
) -> dict:
    catalog = load_catalog(catalog_path)
    tables_dir, index_dir, inferred_lua_dir = _infer_sibling_dirs(catalog, Path(catalog_path))
    if lua_root is not None and not Path(lua_root).is_dir():
        raise XianError(f"指定的源码目录不存在：{lua_root}。请核对与导表的版本是否一致。")
    active_lua_dir = Path(lua_root) if lua_root is not None else inferred_lua_dir

    asked = ask(catalog, question, limit=25)
    planned = plan(
        question,
        index_dir=str(index_dir) if index_dir else "<索引目录>",
        tables_dir=str(tables_dir) if tables_dir else "<导表目录>",
        lua_dir=str(active_lua_dir) if active_lua_dir else "<反编译Lua目录>",
        catalog_path=str(catalog_path),
    )
    history_note = same_channel_history(history or [])

    facts: list[dict] = []
    inferences: list[dict] = []
    hypotheses: list[str] = []
    unknown: list[str] = []
    if "updates" in planned["tags"] and history_note["reason"]:
        unknown.append(history_note["reason"])

    # 1. Exact name matches + cross-table semantic link tracing for top 3 matched IDs
    linked_evidence = []
    if asked["name_hits"]:
        for hit in asked["name_hits"][:10]:
            facts.append(
                {
                    "statement": f"目录索引 `{hit['table']}` 记录 `{hit['id']}` 的 `{hit['field']}` 匹配名称 `{hit['value']}`。",
                    "value": hit["value"],
                    "channel": hit.get("channel"),
                    "version": hit.get("version"),
                    "snapshot": hit.get("snapshot"),
                    "table": hit["table"],
                    "id": hit["id"],
                }
            )
        if tables_dir is not None:
            seen_ids: set[str] = set()
            for hit in asked["name_hits"][:3]:
                rid = str(hit["id"])
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
                try:
                    lrep = link_id(tables_dir, rid, asked["provenance"], limit=12, mode="semantic")
                    if lrep.get("semantic_count", 0) > 0:
                        linked_evidence.append(
                            {
                                "record_id": rid,
                                "label": hit["value"],
                                "semantic_count": lrep["semantic_count"],
                                "tables_matched": lrep["tables_matched"],
                                "top_semantic_hits": lrep["semantic_hits"][:8],
                            }
                        )
                        facts.append(
                            {
                                "statement": f"`{hit['value']}` (`ID={rid}`) 有 `{lrep['semantic_count']}` 处候选关联，需核对字段含义与读取位置。",
                                "referenced_tables": sorted({h["table"] for h in lrep["semantic_hits"]}),
                            }
                        )
                except (OSError, ValueError, XianError) as exc:
                    unknown.append(f"ID {rid} 引用检索失败：{exc}")
    else:
        hypotheses.append("目录名称索引 (`name`/`title`/`skill_name`) 未直接命中字面名称；问题可能指向机制规则、字段名或说明文案 (`helper_tip`)。")

    # 2. Inspect actual matched tables on disk (pull real schema + matching rows!)
    table_inspections = []
    if asked["table_hits"]:
        for th in asked["table_hits"][:8]:
            tpath = Path(th["path"]) if th.get("path") else (tables_dir / th["table"] if tables_dir else Path(""))
            labels = [hit["value"] for hit in asked["name_hits"] if hit["table"] == th["table"]]
            sampled = _sample_table_records(tpath, labels + asked["literals"])
            if not sampled["readable"]:
                unknown.append(f"无法读取索引指向的 {th['table']}，请核对导表与索引是否同版。")
            elif th.get("data_status") == "runtime_generated":
                unknown.append(f"{th['table']} 是动态表，需核对分片和实际加载入口。")
            table_inspections.append(
                {
                    "table": th["table"],
                    "entries": th["entries"],
                    "data_status": th.get("data_status"),
                    "fields": (th.get("fields") or [])[:30],
                    "matched_rows": sampled.get("matched_rows") or [],
                    "sample_rows": sampled.get("sample_rows") or [],
                }
            )
            if sampled.get("matched_rows"):
                facts.append(
                    {
                        "statement": f"配置表 `{th['table']}`（共 `{th['entries']}` 条）中检出 `{len(sampled['matched_rows'])}` 条包含问题关键词的真实记录。",
                        "table": th["table"],
                        "sample_ids": [r["id"] for r in sampled["matched_rows"][:5]],
                    }
                )
        inferences.append(
            {
                "statement": "以下是按名称和字段匹配的候选表，抽样不能证明当前玩法实际读取了这些表。",
                "tables": [row["table"] for row in asked["table_hits"][:12]],
            }
        )

    # Prefer readers over generated config declarations, using a single bounded query.
    code_snippets = []
    search_terms = planned["consumer_terms"] or (asked["literals"][:2] + asked["topic_tokens"][:2])
    if active_lua_dir is None:
        unknown.append("缺少对应版本的业务源码，尚未核实实际生效条件。")
    elif search_terms:
        pattern = "|".join(re.escape(term) for term in search_terms)
        sres = search_text(active_lua_dir, pattern, limit=24, regex=True, logic_only=True, context=1)
        grouped = {}
        specific_first = sorted(search_terms, key=len, reverse=True)
        for hit in sres["matches"]:
            for term in specific_first:
                if term.lower() in hit["snippet"].lower():
                    grouped.setdefault(term, []).append(hit)
                    break
        code_snippets = [{"term": term, "matches": hits[:6]} for term, hits in grouped.items()]
        if sres["skipped_oversize"]:
            unknown.append(f"有 {sres['skipped_oversize']} 个源码文件超过检索大小上限。")
        if not code_snippets:
            unknown.append("在本次有限检索中未找到读取位置。请核对别名、动态键和反编译缺口。")
        if code_snippets:
            inferences.append(
                {
                    "statement": f"在反编译 Lua 源码中定位到 `{sum(len(x['matches']) for x in code_snippets)}` 处代码行命中，可继续用 `xian lua extract-fn` 提取完整函数逻辑。",
                    "files": sorted({m["rel"] for x in code_snippets for m in x["matches"]}),
                }
            )

    if set(planned["tags"]) & {"training", "skill", "pvp", "mijing", "events", "affix_scope"}:
        unknown.append("本次只检索了客户端证据，不能确定服务端最终结算。")

    evidence_bundle = {
        "question": question,
        "provenance": asked["provenance"],
        "topic_tokens": asked.get("topic_tokens"),
        "literals": asked.get("literals"),
        "name_hits": asked["name_hits"],
        "table_inspections": table_inspections,
        "cross_table_links": linked_evidence,
        "lua_code_matches": code_snippets,
    }

    report = {
        "tool_version": __version__,
        "question": question,
        "provenance": asked["provenance"],
        "plan": planned,
        "evidence_summary": {
            "name_hits": len(asked["name_hits"]),
            "table_hits": len(asked["table_hits"]),
            "tables_inspected": len(table_inspections),
            "cross_table_entities_linked": len(linked_evidence),
            "lua_code_groups": len(code_snippets),
        },
        "已确认事实": facts,
        "有证据支持的推断": inferences,
        "待验证假设": hypotheses,
        "当前无法判断": [item for item in unknown if item],
        "sections": list(SECTIONS),
    }

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evidence_bundle.json").write_text(json.dumps(evidence_bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 研究证据包与初筛报告：{question}",
        "",
        f"- 数据来源：`{asked['provenance']}`",
        f"- 路由标签：`{planned.get('tags')}` | 映射表词根：`{asked.get('topic_tokens')}` | 提取字面词：`{asked.get('literals')}`",
        f"- 详细证据文件：`{(out_dir / 'evidence_bundle.json').name}`",
        "",
    ]
    for title in SECTIONS:
        rows = report[title]
        if not rows:
            continue
        lines.extend([f"## {title}", ""])
        for row in rows:
            if isinstance(row, dict):
                lines.append(f"- {row.get('statement') or row}")
            else:
                lines.append(f"- {row}")
        lines.append("")

    if code_snippets:
        lines.extend(["## 待核对的客户端读取位置", ""])
        for group in code_snippets:
            for hit in group["matches"][:2]:
                lines.append(f"- `{hit['rel']}:{hit['line']}`：`{hit['snippet']}`")
        lines.append("")

    if table_inspections:
        lines.extend(["## 命中的候选表字段与记录快照", ""])
        for ti in table_inspections[:6]:
            lines.append(f"- **`{ti['table']}`** (记录数={ti['entries']}, 状态={ti.get('data_status')}) | 字段前 15 项: `{', '.join(ti['fields'][:15])}`")
            for mr in (ti.get("matched_rows") or [])[:2]:
                lines.append(f"  - 匹配记录 `{mr['id']}`: `{json.dumps(mr['row'], ensure_ascii=False)}`")
        lines.append("")

    lines.extend(["## 建议后续执行步骤", ""])
    for step in planned.get("steps") or []:
        lines.append(f"- `{step['command']}` — {step['why']}")
    lines.append("")

    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return {
        "out": str(out_dir),
        "evidence_bundle": str(out_dir / "evidence_bundle.json"),
        "facts": len(facts),
        "tables": len(asked["table_hits"]),
        "names": len(asked["name_hits"]),
        "cross_links": len(linked_evidence),
        "consumer_candidates": [
            {"term": group["term"], "file": hit["rel"], "line": hit["line"]}
            for group in code_snippets for hit in group["matches"][:2]
        ],
        "limitations": unknown,
        "provenance": asked["provenance"],
    }
