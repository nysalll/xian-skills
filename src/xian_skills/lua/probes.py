"""Agile Lua bytecode & source code probes (`bc-grep` and `extract-fn`)."""

from __future__ import annotations

import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.lua.lj_constants import dump_file

_RE_FN_HEADER = re.compile(
    r"^(?P<indent>[ \t]*)(?:local\s+)?function\s+(?P<name>[A-Za-z_][\w\.:_]*)\s*\(|"
    r"^(?P<indent2>[ \t]*)(?:local\s+)?(?P<name2>[A-Za-z_][\w\.]*)\s*=\s*function\s*\(",
    re.M,
)


def bytecode_grep(
    root: Path,
    query: str,
    *,
    regex: bool = False,
    case_sensitive: bool = False,
    limit: int = 80,
) -> dict:
    """Fast search across decrypted LuaJIT bytecode (`.lua`/`.bytes`) without waiting for full decompilation."""
    root = Path(root)
    if not root.exists():
        raise XianError(f"字节码路径不存在：{root}")
    if not query:
        raise XianError("搜索词不能为空")

    flags = 0 if case_sensitive else re.I
    raw_pat = query.encode("utf-8") if regex else re.escape(query).encode("utf-8")
    byte_rx = re.compile(raw_pat, flags)
    str_rx = re.compile(query if regex else re.escape(query), flags)

    candidates = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".lua", ".bytes"} and not p.name.startswith("."))

    hits = []
    scanned = 0
    for fp in candidates:
        scanned += 1
        try:
            raw = fp.read_bytes()
        except OSError:
            continue
        found = byte_rx.findall(raw)
        if not found:
            continue
        rel = fp.name if root.is_file() else fp.relative_to(root).as_posix()
        matched_constants: list[str] = []
        if raw.startswith(b"\x1bLJ"):
            dumped = dump_file(fp)
            if not dumped.get("error"):
                matched_constants = [s for s in (dumped.get("strings") or []) if str_rx.search(s)][:15]
        hits.append(
            {
                "rel": rel,
                "path": str(fp),
                "match_count": len(found),
                "bytes": len(raw),
                "lj": raw.startswith(b"\x1bLJ"),
                "matched_strings": matched_constants,
            }
        )

    hits.sort(key=lambda h: (-h["match_count"], h["rel"]))
    return {
        "q": query,
        "regex": regex,
        "scanned_files": scanned,
        "matched_files": len(hits),
        "hits": hits[:limit],
    }


def _parse_top_functions(text: str) -> list[dict]:
    lines = text.splitlines()
    line_offsets = [0]
    for ln in lines:
        line_offsets.append(line_offsets[-1] + len(ln) + 1)

    def _offset_to_line(pos: int) -> int:
        # 1-indexed binary search
        lo, hi = 0, len(lines) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if line_offsets[mid] <= pos < line_offsets[mid + 1]:
                return mid + 1
            if pos < line_offsets[mid]:
                hi = mid - 1
            else:
                lo = mid + 1
        return max(1, len(lines))

    raw_starts = []
    for m in _RE_FN_HEADER.finditer(text):
        nm = m.group("name") or m.group("name2")
        ind = len((m.group("indent") or m.group("indent2") or "").expandtabs(4))
        lineno = _offset_to_line(m.start())
        raw_starts.append((lineno, ind, nm))

    results = []
    total_lines = len(lines)
    for idx, (start_ln, ind, nm) in enumerate(raw_starts):
        # Find where this function ends: either a matching-indent `end` or right before the next same/outer-indent function
        end_ln = raw_starts[idx + 1][0] - 1 if idx + 1 < len(raw_starts) else total_lines
        for probe_ln in range(start_ln + 1, end_ln + 1):
            raw_line = lines[probe_ln - 1]
            stripped = raw_line.strip()
            cur_ind = len(raw_line[: len(raw_line) - len(raw_line.lstrip())].expandtabs(4))
            if cur_ind <= ind and (stripped == "end" or stripped.startswith("end)") or stripped.startswith("end,")):
                end_ln = probe_ln
                break
        short = nm.split(".")[-1].split(":")[-1]
        results.append(
            {
                "name": nm,
                "short_name": short,
                "start_line": start_ln,
                "end_line": end_ln,
            }
        )
    return results


def extract_functions(
    lua_file: Path,
    *,
    names: list[str] | None = None,
    line_range: tuple[int, int] | None = None,
) -> dict:
    """Extract specific function bodies or a line slice from a (potentially huge) decompiled `.lua` file."""
    lua_file = Path(lua_file)
    if not lua_file.is_file():
        raise XianError(f"Lua 文件不存在：{lua_file}")

    text = lua_file.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    all_fns = _parse_top_functions(text)

    if line_range is not None:
        start_ln = max(1, int(line_range[0]))
        end_ln = min(len(lines), max(start_ln, int(line_range[1])))
        numbered = [f"{ln:6d}| {lines[ln - 1]}" for ln in range(start_ln, end_ln + 1)]
        return {
            "file": str(lua_file),
            "mode": "line_range",
            "total_lines": len(lines),
            "start_line": start_ln,
            "end_line": end_ln,
            "code": "\n".join(numbered),
        }

    if not names:
        return {
            "file": str(lua_file),
            "mode": "list_functions",
            "total_lines": len(lines),
            "function_count": len(all_fns),
            "functions": all_fns[:300],
        }

    wanted = {n.strip() for n in names if n.strip()}
    wanted_lower = {n.lower() for n in wanted}
    extracted = []
    for fn in all_fns:
        if (
            fn["name"] in wanted
            or fn["short_name"] in wanted
            or fn["name"].lower() in wanted_lower
            or fn["short_name"].lower() in wanted_lower
            or any(w in fn["name"].lower() for w in wanted_lower)
        ):
            s_ln, e_ln = fn["start_line"], fn["end_line"]
            numbered = [f"{ln:6d}| {lines[ln - 1]}" for ln in range(s_ln, e_ln + 1)]
            extracted.append(
                {
                    **fn,
                    "lines": e_ln - s_ln + 1,
                    "code": "\n".join(numbered),
                }
            )

    return {
        "file": str(lua_file),
        "mode": "extract_functions",
        "requested": sorted(wanted),
        "matched_count": len(extracted),
        "functions": extracted,
    }
