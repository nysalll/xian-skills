"""Composable queries over indexes, exported tables, and text/code corpora."""

from __future__ import annotations

import json
import operator
import re
from pathlib import Path

from xian_skills.config.model import normalize_path
from xian_skills.errors import XianError

OPS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "gt": operator.gt,
    "ge": operator.ge,
    "lt": operator.lt,
    "le": operator.le,
    "contains": lambda left, right: right in left if isinstance(left, str) else right in str(left),
}


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _table_payload(path: Path):
    payload = _load_json(path)
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def query_index(index_dir: Path, kind: str, text: str, limit: int = 50) -> dict:
    index_dir = normalize_path(index_dir) or Path(index_dir)
    master_path = index_dir / "master_index.json"
    func_path = index_dir / "function_index.json"
    const_path = index_dir / "constants_index.json"
    if not master_path.is_file():
        raise XianError(f"没有索引：{master_path}。先运行 xian lua build 或 xian lua index")
    master = _load_json(master_path)
    needle = text.lower()
    hits = []
    if kind == "file":
        hits = [row for row in master.get("files") or [] if needle in row["rel"].lower()]
    elif kind == "table":
        hits = [row for row in master.get("tables") or [] if needle in row["rel"].lower()]
    elif kind == "field":
        for row in master.get("tables") or []:
            matched = [field for field in row.get("fields") or [] if needle in field.lower()]
            if matched:
                hits.append({**row, "matched_fields": matched})
    elif kind == "func":
        functions = _load_json(func_path) if func_path.is_file() else {}
        for name, locs in functions.items():
            if needle in name.lower():
                hits.append({"name": name, "locations": locs[:12], "count": len(locs)})
    elif kind == "const":
        if not const_path.is_file():
            raise XianError(f"没有常量池索引：{const_path}。构建时加 --with-constants 或运行 xian lua bc-grep")
        cdata = _load_json(const_path)
        for fitem in cdata.get("files") or []:
            m_strs = [s for s in (fitem.get("strings") or []) if needle in s.lower()]
            if m_strs:
                hits.append({"rel": fitem["rel"], "matched_strings": m_strs[:12], "count": len(m_strs)})
    else:
        raise XianError("kind 必须是 file、table、field、func 或 const")
    return {"kind": kind, "q": text, "scope": "索引只说明存在定义或文本，不能证明调用和生效。",
            "count": len(hits), "hits": hits[:limit]}


def _number(text: str):
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return text


def query_table(path: Path, field: str | None, op: str | None, value: str | None, limit: int = 50) -> dict:
    path = normalize_path(path) or Path(path)
    raw_payload = _load_json(path)
    data = raw_payload["data"] if isinstance(raw_payload, dict) and "data" in raw_payload else raw_payload
    if isinstance(data, dict):
        items = list(data.items())
    elif isinstance(data, list):
        items = [(str(idx), item) for idx, item in enumerate(data)]
    else:
        raise XianError("表数据不是对象或数组，无法按字段筛选")
    rows = []
    compare = OPS.get(op or "eq")
    if op and compare is None:
        raise XianError(f"不支持的比较 {op}")
    expected = _number(value) if value is not None else None
    for key, row in items:
        if field is None:
            rows.append({"id": str(key), "row": row})
        elif isinstance(row, dict) and field in row:
            current = row[field]
            if op is None or compare(current, expected):
                rows.append({"id": str(key), "value": current, "row": row})
        if len(rows) >= limit:
            break
    result = {"table": str(path), "scope": "仅导表记录。无匹配不等于值为零或玩法已废弃。",
              "count": len(rows), "hits": rows}
    if isinstance(raw_payload, dict):
        if raw_payload.get("data_status"):
            result["data_status"] = raw_payload["data_status"]
        if raw_payload.get("runtime_hint"):
            result["runtime_hint"] = raw_payload["runtime_hint"]
        if raw_payload.get("part_pattern"):
            result["part_pattern"] = raw_payload["part_pattern"]
        if raw_payload.get("shard_group"):
            result["shard_group"] = raw_payload["shard_group"]
    return result


_LUA_NONCODE = re.compile(
    r"(?P<long>(?:--)?\[(?P<eq>=*)\[.*?(?:\](?P=eq)\]|\Z))"
    r"|--[^\n]*"
    r"""|(?P<quoted>"(?:\\.|[^"\\])*(?:"|\Z)|'(?:\\.|[^'\\])*(?:'|\Z))""",
    re.DOTALL,
)


def _lua_code(body: str) -> str:
    """Mask comments and literals without moving lines. Keep explicit key lookups."""
    def mask(match):
        if match.group("quoted") and re.fullmatch(r"""['"][A-Za-z_]\w*['"]""", match[0]):
            before = body[max(0, match.start() - 40):match.start()].rstrip()
            after = body[match.end():match.end() + 16].lstrip()
            if (before.endswith("[") and after.startswith("]")) or re.search(
                r"\b(?:query|get_config|get_calc|get_dbase|rawget)\s*\($", before
            ):
                return match[0]
        return "\n".join(" " * len(part) for part in match[0].split("\n"))

    return _LUA_NONCODE.sub(mask, body)


def search_text(
    root: Path,
    text: str,
    limit: int = 40,
    *,
    regex: bool = False,
    context: int = 0,
    split_escaped_newlines: bool = True,
    max_size_bytes: int = 32_000_000,
    logic_only: bool = False,
) -> dict:
    """Search `.lua`/`.json`/`.txt`/`.md` with exact line numbers, context lines, and `\\n`-split help snippets."""
    root = normalize_path(root) or Path(root)
    if not root.exists():
        raise XianError(f"搜索目录不存在：{root}")

    rx = re.compile(text if regex else re.escape(text), 0 if logic_only else re.I)
    hit_files: list[str] = []
    matches: list[dict] = []
    skipped_oversize = 0
    unreadable = 0
    limited = False

    candidates = [root] if root.is_file() else sorted(root.rglob("*"))
    for path in candidates:
        if logic_only and (path.suffix.lower() != ".lua" or
                          {"config_lua", "config_fix", "_decompile_tmp"}.intersection(p.lower() for p in path.parts)):
            continue
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in {".lua", ".json", ".txt", ".md"}:
            continue
        try:
            fsize = path.stat().st_size
        except OSError:
            unreadable += 1
            continue
        if fsize > max_size_bytes:
            skipped_oversize += 1
            continue
        try:
            body = path.read_text(encoding="utf-8", errors="strict" if logic_only else "ignore")
        except (OSError, UnicodeDecodeError):
            unreadable += 1
            continue
        if not rx.search(body):
            continue

        original = body.split("\n") if logic_only else None
        if logic_only:
            body = _lua_code(body)
            if not rx.search(body):
                continue
        hit_files.append(str(path))
        rel = path.name if root.is_file() else path.relative_to(root).as_posix()
        lines = body.split("\n") if logic_only else body.splitlines()
        file_line_hits = 0
        for idx, raw_line in enumerate(lines):
            if not rx.search(raw_line):
                continue
            lineno = idx + 1
            snippets: list[str] = []
            source_snippet = None
            if not logic_only and split_escaped_newlines and "\\n" in raw_line and len(raw_line) > 160:
                for seg in raw_line.split("\\n"):
                    if rx.search(seg):
                        s_clean = seg.strip()
                        snippets.append(s_clean[:320] + (" ..." if len(s_clean) > 320 else ""))
            if not snippets:
                # Center window around match if line is huge (like compact single-line JSON)
                m = rx.search(raw_line)
                if len(raw_line) > 320 and m is not None:
                    lo = max(0, m.start() - 120)
                    hi = min(len(raw_line), m.end() + 160)
                    prefix = "... " if lo > 0 else ""
                    suffix = " ..." if hi < len(raw_line) else ""
                    snippets.append(f"{prefix}{raw_line[lo:hi].strip()}{suffix}")
                    if original is not None:
                        source_snippet = f"{prefix}{original[idx][lo:hi].strip()}{suffix}"
                else:
                    snippets.append(raw_line.strip())
                    if original is not None:
                        source_snippet = original[idx].strip()

            source = original or lines
            ctx_before = [source[j][:200] for j in range(max(0, idx - context), idx)] if context > 0 else []
            ctx_after = [source[j][:200] for j in range(idx + 1, min(len(lines), idx + 1 + context))] if context > 0 else []

            for snip in snippets[:3]:
                matches.append(
                    {
                        "file": str(path),
                        "rel": rel,
                        "line": lineno,
                        "snippet": source_snippet or snip,
                        **({"code": snip} if logic_only else {}),
                        **({"context_before": ctx_before} if ctx_before else {}),
                        **({"context_after": ctx_after} if ctx_after else {}),
                    }
                )
                file_line_hits += 1
                if file_line_hits >= 8 or len(matches) >= max(limit * 3, 60):
                    break
            if file_line_hits >= 8:
                limited = True
                break

        if len(hit_files) >= limit:
            limited = True
            break

    return {
        "q": text,
        "regex": regex,
        "count": len(hit_files),
        "hits": hit_files,
        "line_matches_count": len(matches),
        "matches": matches[: max(limit * 2, 40)],
        "skipped_oversize": skipped_oversize,
        "unreadable_files": unreadable,
        "limited": limited or len(matches) > max(limit * 2, 40),
    }
