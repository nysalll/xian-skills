"""Execute an evidence-collecting research pass over exported tables, cross-table links, and Lua code."""

from __future__ import annotations

import json
from pathlib import Path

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
    active_lua_dir = Path(lua_root) if lua_root and Path(lua_root).is_dir() else inferred_lua_dir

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
    unknown: list[str] = [
        "客户端配置表与 UI 脚本仅证明客户端展示与本地换算规则；最终伤害/掉落结算以服务器运行时为准。",
        history_note["reason"] or "同一渠道具备多份完整快照，可进一步执行同渠道版本演进对比。",
    ]

    # 1. Exact name matches + cross-table semantic link tracing for top 3 matched IDs
    linked_evidence = []
    if asked["name_hits"]:
        for hit in asked["name_hits"][:10]:
            facts.append(
                {
                    "statement": f"配置表 `{hit['table']}` 记录 `{hit['id']}` 的 `{hit['field']}` 精确命中名称 `{hit['value']}`。",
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
                                "statement": f"实体 `{hit['value']}` (`ID={rid}`) 在 `{lrep['tables_matched']}` 张配置表中存在 `{lrep['semantic_count']}` 处明确跨表引用 (`semantic_reference`)。",
                                "referenced_tables": sorted({h["table"] for h in lrep["semantic_hits"]}),
                            }
                        )
                except Exception:
                    pass
    else:
        hypotheses.append("目录名称索引 (`name`/`title`/`skill_name`) 未直接命中字面名称；问题可能指向机制规则、字段名或说明文案 (`helper_tip`)。")

    # 2. Inspect actual matched tables on disk (pull real schema + matching rows!)
    table_inspections = []
    if asked["table_hits"]:
        for th in asked["table_hits"][:8]:
            tpath = Path(th["path"]) if th.get("path") else (tables_dir / th["table"] if tables_dir else Path(""))
            sampled = _sample_table_records(tpath, asked.get("literals") or []) if tpath and str(tpath) else {"readable": False}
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
                "statement": "根据游戏系统术语映射与全量字段索引，下列配置表与当前研究问题直接相关，已提取字段结构与样本记录供核查。",
                "tables": [row["table"] for row in asked["table_hits"][:12]],
            }
        )

    # 3. Search `helper_tip` or decompiled Lua code if available
    code_snippets = []
    search_terms = (asked.get("literals") or [])[:2] + (asked.get("topic_tokens") or [])[:2]
    if active_lua_dir is not None and search_terms:
        for sterm in search_terms[:2]:
            try:
                sres = search_text(active_lua_dir, sterm, limit=8)
                if sres.get("matches"):
                    code_snippets.append({"term": sterm, "matches": sres["matches"][:6]})
            except Exception:
                pass
        if code_snippets:
            inferences.append(
                {
                    "statement": f"在反编译 Lua 源码中定位到 `{sum(len(x['matches']) for x in code_snippets)}` 处代码行命中，可继续用 `xian lua extract-fn` 提取完整函数逻辑。",
                    "files": sorted({m["rel"] for x in code_snippets for m in x["matches"]}),
                }
            )

    unknown.append("涉及战斗多乘区叠算顺序、随机掉落真实出率或对手隐藏面板的部分，在缺少受控抓包样本前不能断定为已验证事实。")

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
        lines.append(f"## {title}")
        lines.append("")
        rows = report[title]
        if not rows:
            lines.append("- 无")
        for row in rows:
            if isinstance(row, dict):
                lines.append(f"- {row.get('statement') or row}")
            else:
                lines.append(f"- {row}")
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
        "provenance": asked["provenance"],
    }
