"""Compare snapshots, exported table trees, and Lua logic trees to generate comprehensive update reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from xian_skills.client.sync import inspect_snapshot_completeness
from xian_skills.errors import XianError
from xian_skills.events.analyze import analyze, to_markdown as events_to_markdown
from xian_skills.storage.warehouse import diff_manifests
from xian_skills.updates.logic_diff import diff_lua_logic, format_logic_diff_markdown
from xian_skills.updates.records import diff_table_tree, to_markdown as records_to_markdown


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compare_dirs(left: Path, right: Path) -> dict:
    left = Path(left)
    right = Path(right)
    if not left.is_dir():
        raise XianError(f"左侧目录不存在：{left}")
    if not right.is_dir():
        raise XianError(f"右侧目录不存在：{right}")
    left_map = {path.relative_to(left).as_posix(): path for path in left.rglob("*") if path.is_file() and not path.name.startswith(".")}
    right_map = {path.relative_to(right).as_posix(): path for path in right.rglob("*") if path.is_file() and not path.name.startswith(".")}
    added = sorted(set(right_map) - set(left_map))
    removed = sorted(set(left_map) - set(right_map))
    changed = []
    for rel in sorted(set(left_map) & set(right_map)):
        if left_map[rel].stat().st_size != right_map[rel].stat().st_size or _sha(left_map[rel]) != _sha(right_map[rel]):
            changed.append(rel)
    return {"added": added, "removed": removed, "changed": changed, "left_files": len(left_map), "right_files": len(right_map)}


def compare_snapshots(left: dict, right: dict) -> dict:
    left_comp = inspect_snapshot_completeness(left)
    right_comp = inspect_snapshot_completeness(right)
    raw_diff = diff_manifests(left, right)
    warnings = []
    if not left_comp["complete"] or not right_comp["complete"]:
        warnings.append("至少一侧快照为 incomplete（不完整），严禁将文件缺失直接解释为版本删除或新增。")
    if left_comp["has_apk_base"] != right_comp["has_apk_base"]:
        warnings.append("两侧快照的 APK 底包覆盖状态不一致（一侧含 APK 底包、另一侧仅含热更目录），直接比较会产生底包假差异。")
    return {
        **raw_diff,
        "left_completeness": left_comp,
        "right_completeness": right_comp,
        "warnings": warnings,
    }


def render_report(
    title: str,
    diff: dict,
    left_label: str,
    right_label: str,
    event_report: dict | None = None,
    records_report: dict | None = None,
    logic_report: dict | None = None,
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- 左侧：`{left_label}`",
        f"- 右侧：`{right_label}`",
        f"- 物理文件新增：`{len(diff.get('added') or [])}` | 物理文件删除：`{len(diff.get('removed') or [])}` | 物理文件变化：`{len(diff.get('changed') or [])}`",
        "",
        "> 边界说明：客户端配置与脚本差异只说明客户端包内数据发生了上述改动，服务器开关、灰度排期或纯服务端结算规则需结合线上实测确认。",
        "",
    ]
    if records_report:
        lines.extend([records_to_markdown(records_report), ""])
    else:
        lines.extend(["## 物理文件新增", ""])
        for rel in (diff.get("added") or [])[:80]:
            lines.append(f"- `{rel}`")
        lines.extend(["", "## 物理文件删除", ""])
        for rel in (diff.get("removed") or [])[:80]:
            lines.append(f"- `{rel}`")
        lines.extend(["", "## 物理文件变化", ""])
        for rel in (diff.get("changed") or [])[:80]:
            lines.append(f"- `{rel}`")
        lines.append("")

    if logic_report:
        lines.extend([format_logic_diff_markdown(logic_report), ""])

    if event_report:
        lines.extend([events_to_markdown(event_report), ""])
    return "\n".join(lines)


def write_report(path: Path, text: str, meta: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.with_suffix(path.suffix + ".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def report_from_tables(
    left: Path,
    right: Path,
    out: Path,
    title: str = "版本更新全审计报告",
    *,
    relation: str = "same-channel",
    left_lua: Path | None = None,
    right_lua: Path | None = None,
) -> dict:
    left = Path(left)
    right = Path(right)

    # Support passing `xian lua build` workspace roots directly (containing `tables/` and `src/`)!
    left_tables = left / "tables" if (left / "tables").is_dir() else left
    right_tables = right / "tables" if (right / "tables").is_dir() else right
    if left_lua is None and (left / "src").is_dir():
        left_lua = left / "src"
    if right_lua is None and (right / "src").is_dir():
        right_lua = right / "src"

    diff = compare_dirs(left_tables, right_tables)
    has_json = any(p.suffix == ".json" for p in right_tables.rglob("*.json") if p.is_file() and not p.name.startswith("."))

    records_rep = None
    events_rep = None
    if has_json:
        records_rep = diff_table_tree(
            left_tables,
            right_tables,
            {"label": "旧版/左侧", "path": str(left_tables)},
            {"label": "新版/右侧", "path": str(right_tables)},
            relation,
            merge_shards=True,
        )
        # Focus event analysis on changed/added tables if possible so update reports don't dump 500 unchanged historical tables!
        changed_stems = [
            re_escape_stem(row["table"])
            for row in (records_rep.get("tables") or [])
            if row.get("status") in ("added", "changed")
        ]
        filt = "|".join(changed_stems[:40]) if changed_stems else None
        try:
            events_rep = analyze(right_tables, left_tables, table_filter=filt, limit=30)
        except Exception:
            events_rep = None

    logic_rep = None
    if left_lua is not None and right_lua is not None and Path(left_lua).is_dir() and Path(right_lua).is_dir():
        logic_rep = diff_lua_logic(Path(left_lua), Path(right_lua))

    text = render_report(title, diff, str(left), str(right), events_rep, records_rep, logic_rep)
    meta = {
        "left": str(left),
        "right": str(right),
        "diff_counts": {key: len(diff[key]) for key in ("added", "removed", "changed")},
        "records_summary": records_rep.get("summary") if records_rep else None,
        "logic_summary": {
            "added": logic_rep["added_count"],
            "removed": logic_rep["removed_count"],
            "modified": logic_rep["modified_count"],
        }
        if logic_rep
        else None,
    }
    write_report(out, text, meta)
    return {
        "out": str(out),
        "diff": meta["diff_counts"],
        "records_summary": meta["records_summary"],
        "logic_summary": meta["logic_summary"],
    }


def re_escape_stem(table_name: str) -> str:
    import re

    stem = table_name[:-4] if table_name.endswith(".lua") else table_name
    return re.escape(stem)
