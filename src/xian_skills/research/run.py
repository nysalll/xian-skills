"""Execute an evidence-collecting research pass over exported tables, cross-table links, and Lua code."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.query.ask import NAME_FIELDS, ask, link_id, load_catalog, table_stem
from xian_skills.research.evidence import assess, check_sources, find_references
from xian_skills.research.plan import SECTIONS, plan
from xian_skills.updates.records import same_channel_history
from xian_skills.version import __version__


def _sample_table_records(table_path: Path, literals: list[str], digest: str | None, max_samples: int = 5) -> dict:
    """Only entity names and record keys identify rows. Body text is not an entity match."""
    if not table_path.is_file():
        return {"readable": False, "matched_rows": [], "sample_rows": []}
    try:
        raw = table_path.read_bytes()
        if digest and hashlib.sha256(raw).hexdigest() != digest:
            raise XianError(f"{table_path.name} 在建索引后发生变化，请重建 catalog 再核对机制。")
        payload = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError):
        return {"readable": False, "matched_rows": [], "sample_rows": []}

    data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
    if not isinstance(data, (dict, list)):
        return {"readable": False, "matched_rows": [], "sample_rows": []}

    needles = set(literals)
    items = data.items() if isinstance(data, dict) else enumerate(data)
    matched_rows = []
    sample_rows = []
    for key, row in items:
        if len(sample_rows) < 2:
            sample_rows.append({"id": str(key), "row": _compact_obj(row)})
        record_id = key if isinstance(data, dict) else (row.get("id") if isinstance(row, dict) else None)
        match = "key" if record_id is not None and str(record_id) in needles else None
        if isinstance(row, dict):
            for field in sorted(NAME_FIELDS):
                if isinstance(row.get(field), str) and row[field] in needles:
                    match = field
                    break
        if match:
            matched_rows.append({
                "id": str(record_id) if record_id is not None else f"position:{key}",
                "matched_by": match,
                "row": _compact_obj(row),
            })
            if len(matched_rows) >= max_samples:
                break
    return {
        "readable": True,
        "entries": len(data),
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
    lua_dir = (ws_root / "src") if tables_dir and (ws_root / "src").is_dir() else None
    return tables_dir, index_dir, lua_dir


def run_question(
    question: str,
    catalog_path: Path,
    out_dir: Path | None,
    history: list[dict] | None = None,
    *,
    lua_root: Path | None = None,
    channel: str = "",
    terms: list[str] | None = None,
) -> dict:
    catalog = load_catalog(catalog_path)
    tables_dir, index_dir, inferred_lua_dir = _infer_sibling_dirs(catalog, Path(catalog_path))
    if lua_root is not None and not Path(lua_root).is_dir():
        raise XianError(f"指定的源码目录不存在：{lua_root}。请核对与导表的版本是否一致。")
    active_lua_dir = Path(lua_root) if lua_root is not None else inferred_lua_dir
    terms = list(dict.fromkeys(t.strip() for t in terms or [] if t.strip()))
    asked = ask(catalog, " ".join([question, *terms]), limit=25)
    provenance = asked["provenance"]
    source_warnings = check_sources(provenance, tables_dir, active_lua_dir, channel)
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
    unknown: list[str] = [*source_warnings, *asked["warnings"]]
    if not tables_dir:
        unknown.append("索引原导表目录不可用，名称记录不能代替实际表值。")
    if any(not th.get("sha256") for th in asked["table_hits"][:8]):
        unknown.append("旧索引缺少导表指纹，无法排除建索引后换表；请重建 catalog。")
    if "updates" in planned["tags"]:
        unknown.append("本次只查一个索引。要断言新增、删除或改版，必须比较两版配置与入口代码。")
        if history and history_note["reason"]:
            unknown.append(history_note["reason"])

    # 1. Exact name matches + cross-table semantic link tracing for top 3 matched IDs
    linked_evidence = []
    if asked["name_hits"]:
        for hit in asked["name_hits"][:10]:
            inferences.append(
                {
                    "statement": f"索引候选 `{hit['table']}` 记录 `{hit['id']}` 的 `{hit['field']}` 匹配 `{hit['value']}`。",
                    "value": hit["value"],
                    "channel": hit.get("channel"),
                    "version": hit.get("version"),
                    "snapshot": hit.get("snapshot"),
                    "table": hit["table"],
                    "id": hit["id"],
                }
            )
        if tables_dir is not None and out_dir is not None:
            seen_ids: set[str] = set()
            for hit in asked["name_hits"][:3]:
                rid = str(hit["id"])
                if rid in seen_ids or hit.get("id_kind") == "position" or hit["value"] not in question:
                    continue
                if not hit.get("id_kind"):
                    unknown.append("旧索引未区分记录键与数组位置，已跳过自动 ID 反查。")
                    continue
                seen_ids.add(rid)
                try:
                    lrep = link_id(tables_dir, rid, asked["provenance"], limit=12, mode="semantic")
                    if lrep["unreadable_files"] or lrep["truncated_depth"] or lrep["semantic_count"] > 12:
                        unknown.append(f"ID {rid} 的关联结果不完整，存在文件、深度或数量限制。")
                    candidates = [h for h in lrep["semantic_hits"]
                                  if h["relation"] != "primary_key" and h["table"] != hit["table"]]
                    if candidates:
                        linked_evidence.append(
                            {
                                "record_id": rid,
                                "label": hit["value"],
                                "source_table": hit["table"],
                                "semantic_count": len(candidates),
                                "tables_matched": len({h["table"] for h in candidates}),
                                "top_semantic_hits": candidates[:8],
                            }
                        )
                        inferences.append(
                            {
                                "statement": f"`{hit['value']}` (`ID={rid}`) 抽样有 `{len(candidates)}` 处候选关联，需核对字段含义与读取位置。",
                                "referenced_tables": sorted({h["table"] for h in candidates}),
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
            labels = [hit["value"] for hit in asked["name_hits"]
                      if hit["table"] == th["table"] and hit["value"] in question]
            sampled = _sample_table_records(tpath, labels + asked["literals"] + terms + planned["consumer_terms"], th.get("sha256"))
            if not sampled["readable"]:
                unknown.append(f"无法读取索引指向的 {th['table']}，请核对导表与索引是否同版。")
            elif sampled["entries"] != th["entries"]:
                raise XianError(f"{th['table']} 的实际记录数与索引不同，请重建 catalog。")
            table_inspections.append(
                {
                    "table": th["table"],
                    "entries": sampled.get("entries"),
                    "data_status": th.get("data_status"),
                    "fields": (th.get("fields") or [])[:30],
                    "matched_rows": sampled.get("matched_rows") or [],
                    "sample_rows": sampled.get("sample_rows") or [],
                }
            )
            if sampled.get("matched_rows"):
                facts.append(
                    {
                        "statement": f"配置表 `{th['table']}` 名称或记录键匹配：{', '.join(r['id'] for r in sampled['matched_rows'])}。仅说明记录存在。",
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

    # A textual hit is never a verified execution path.
    code_snippets = []
    stems = [re.sub(r"_part\d+$", "", table_stem(t["table"])) for t in table_inspections[:4]]
    search_terms = terms or planned["consumer_terms"] or (stems + asked["literals"][:2] + asked["topic_tokens"][:2])
    if active_lua_dir is None:
        unknown.append("缺少对应版本的业务源码，尚未核实实际生效条件。")
    else:
        code_snippets, limits = find_references(active_lua_dir, search_terms)
        unknown.extend(limits)
    if len(asked["table_hits"]) > len(table_inspections):
        unknown.append("仅抽查排名靠前的 8 张表，不能据此排除其他表。")
    unknown.append("客户端静态证据不能确定服务端开关、实际发奖、结算顺序或隐藏公式。")
    evidence = assess(code_snippets, table_inspections, unknown)
    evidence["terms"] = {
        term: [group["role"] for group in code_snippets if group["term"] == term]
        for term in dict.fromkeys(search_terms)
    }
    summary = {
        "evidence": evidence,
        "provenance": provenance,
        "consumer_candidates": [
            {"term": group["term"], "role": group["role"], "file": hit["rel"], "line": hit["line"]}
            for group in code_snippets for hit in group["matches"][:2]
        ],
        "config_matches": [{"table": t["table"], "keys": [r["id"] for r in t["matched_rows"]]}
                           for t in table_inspections if t["matched_rows"]],
        "facts": len(facts),
        "tables": len(asked["table_hits"]),
        "names": len(asked["name_hits"]),
    }
    if out_dir is None:
        return summary
    summary["limitations"] = evidence["warnings"]

    evidence_bundle = {
        "evidence": evidence,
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
        "evidence": evidence,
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
        "当前无法判断": evidence["warnings"],
        "sections": list(SECTIONS),
    }

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evidence_bundle.json").write_text(json.dumps(evidence_bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 研究证据包与初筛报告：{question}",
        "",
        f"> {evidence['summary']} 服务端规则未知。",
        "",
        *(f"- `{role}`：{tip}" for role, tip in evidence["roles"].items()),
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
        lines.extend(["## 待核对的客户端线索", ""])
        for group in code_snippets:
            for hit in group["matches"][:2]:
                lines.append(f"- `{group['role']}` `{hit['rel']}:{hit['line']}`：`{hit['snippet']}`")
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
        **summary,
        "out": str(out_dir),
        "evidence_bundle": str(out_dir / "evidence_bundle.json"),
        "cross_links": len(linked_evidence),
    }
