"""Non-config Lua business logic diff (`xian updates logic-diff`).

Pairs decompiled Lua scripts across versions by canonical logical path
(e.g. `managers/tiandao_mgr.lua_.lua` -> `managers/tiandao_mgr.lua`),
ignoring `config_lua/` tables, and extracts modified functions, added/removed
code lines, and newly introduced constants or UI strings.
"""

from __future__ import annotations

import difflib
import hashlib
import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.lua.decrypt import normalize_logical_leaf

_RE_FUNC_DEF = re.compile(r"^\s*(?:local\s+)?function\s+([A-Za-z_][\w\.:_]*)\s*\(")
_RE_FUNC_ASSIGN = re.compile(r"^\s*(?:local\s+)?([A-Za-z_][\w\.]*)\s*=\s*function\s*\(")
_RE_STR_LIT = re.compile(r'"([^"\r\n]{2,60})"|\'([^\'\r\n]{2,60})\'')
_RE_CHINESE = re.compile(r"[\u4e00-\u9fff]")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_logic_rel(root: Path, file_path: Path) -> tuple[str | None, str]:
    """Return `(canonical_rel, arch_priority)` or `(None, '')` if `file_path` is a config table."""
    rel_parts = list(file_path.relative_to(root).parts)
    if not rel_parts:
        return None, ""
    arch = "unified"
    if rel_parts[0] in ("Lua64", "Lua32"):
        arch = rel_parts[0]
        rel_parts = rel_parts[1:]
    elif rel_parts[0] == "src" and len(rel_parts) > 1:
        rel_parts = rel_parts[1:]
        if rel_parts and rel_parts[0] in ("Lua64", "Lua32"):
            arch = rel_parts[0]
            rel_parts = rel_parts[1:]

    if not rel_parts:
        return None, ""
    lower_dirs = {p.lower() for p in rel_parts[:-1]}
    if "config_lua" in lower_dirs or "config_fix" in lower_dirs or "_decompile_tmp" in lower_dirs:
        return None, ""
    if rel_parts[-1].startswith("."):
        return None, ""

    rel_parts[-1] = normalize_logical_leaf(rel_parts[-1])
    return "/".join(rel_parts), arch


def _index_logic_tree(root: Path) -> dict[str, Path]:
    found: dict[str, tuple[int, Path]] = {}
    arch_rank = {"Lua64": 0, "unified": 1, "Lua32": 2}
    for p in sorted(root.rglob("*.lua")):
        if not p.is_file():
            continue
        crel, arch = canonical_logic_rel(root, p)
        if crel is None:
            continue
        rank = arch_rank.get(arch, 9)
        prev = found.get(crel)
        if prev is None or rank < prev[0]:
            found[crel] = (rank, p)
    return {k: v[1] for k, v in found.items()}


def _extract_functions_map(lines: list[str]) -> dict[str, str]:
    """Extract `{func_name: normalized_body}` for change attribution."""
    funcs: dict[str, list[str]] = {}
    current_name: str | None = None
    for line in lines:
        s = line.strip()
        if s.startswith("--"):
            continue
        m = _RE_FUNC_DEF.match(line) or _RE_FUNC_ASSIGN.match(line)
        if m:
            current_name = m.group(1)
            funcs.setdefault(current_name, []).append(s)
        elif current_name is not None:
            funcs[current_name].append(s)
    return {k: "\n".join(v) for k, v in funcs.items()}


def _meaningful_code_line(line: str) -> bool:
    s = line.strip()
    if not s or s.startswith("--"):
        return False
    return len(s) >= 4


def diff_lua_logic(
    left: Path,
    right: Path,
    *,
    max_hunk_lines: int = 30,
    context_lines: int = 1,
) -> dict:
    """Compare non-config Lua logic trees across two snapshots/directories."""
    left = Path(left)
    right = Path(right)
    if not left.is_dir():
        raise XianError(f"左侧 Lua 目录不存在：{left}")
    if not right.is_dir():
        raise XianError(f"右侧 Lua 目录不存在：{right}")

    left_idx = _index_logic_tree(left)
    right_idx = _index_logic_tree(right)

    added_keys = sorted(set(right_idx) - set(left_idx))
    removed_keys = sorted(set(left_idx) - set(right_idx))
    common_keys = sorted(set(left_idx) & set(right_idx))

    added_details = []
    for k in added_keys:
        rp = right_idx[k]
        text = rp.read_text(encoding="utf-8", errors="replace")
        fn_map = _extract_functions_map(text.splitlines())
        strs = [m.group(1) or m.group(2) for m in _RE_STR_LIT.finditer(text)]
        cn_strs = list(dict.fromkeys(s for s in strs if s and _RE_CHINESE.search(s)))[:20]
        added_details.append(
            {
                "logical_path": k,
                "right_file": rp.name,
                "bytes": rp.stat().st_size,
                "functions": list(fn_map.keys())[:25],
                "chinese_literals": cn_strs,
            }
        )

    removed_details = [{"logical_path": k, "left_file": left_idx[k].name} for k in removed_keys]

    modified_details = []
    renamed_identical = 0

    for k in common_keys:
        lp = left_idx[k]
        rp = right_idx[k]
        # Fast byte-equality check when neither file changed (note: `-- chunkname` rarely changes if logical path matches)
        if lp.stat().st_size == rp.stat().st_size and _sha256_file(lp) == _sha256_file(rp):
            if lp.name != rp.name:
                renamed_identical += 1
            continue

        a_raw = lp.read_text(encoding="utf-8", errors="replace").splitlines()
        b_raw = rp.read_text(encoding="utf-8", errors="replace").splitlines()
        # Strip `-- chunkname:` header line when comparing semantics so pure suffix drift doesn't trigger false diffs
        a_cmp = [ln for ln in a_raw if not ln.startswith("-- chunkname:")]
        b_cmp = [ln for ln in b_raw if not ln.startswith("-- chunkname:")]
        if a_cmp == b_cmp:
            if lp.name != rp.name:
                renamed_identical += 1
            continue

        fn_old = _extract_functions_map(a_cmp)
        fn_new = _extract_functions_map(b_cmp)
        added_fns = sorted(set(fn_new) - set(fn_old))
        removed_fns = sorted(set(fn_old) - set(fn_new))
        changed_fns = sorted(fn for fn in (set(fn_old) & set(fn_new)) if fn_old[fn] != fn_new[fn])

        udiff = list(difflib.unified_diff(a_cmp, b_cmp, fromfile=f"a/{k}", tofile=f"b/{k}", n=context_lines, lineterm=""))
        plus_lines = [ln[1:].strip()[:240] for ln in udiff if ln.startswith("+") and not ln.startswith("+++") and _meaningful_code_line(ln[1:])]
        minus_lines = [ln[1:].strip()[:240] for ln in udiff if ln.startswith("-") and not ln.startswith("---") and _meaningful_code_line(ln[1:])]

        modified_details.append(
            {
                "logical_path": k,
                "left_file": lp.name,
                "right_file": rp.name,
                "lines_old": len(a_raw),
                "lines_new": len(b_raw),
                "added_lines_count": len(plus_lines),
                "removed_lines_count": len(minus_lines),
                "added_functions": added_fns[:20],
                "removed_functions": removed_fns[:20],
                "changed_functions": changed_fns[:25],
                "added_samples": plus_lines[:max_hunk_lines],
                "removed_samples": minus_lines[: max(12, max_hunk_lines // 2)],
            }
        )

    return {
        "left_logic_files": len(left_idx),
        "right_logic_files": len(right_idx),
        "added_count": len(added_details),
        "removed_count": len(removed_details),
        "modified_count": len(modified_details),
        "renamed_identical_count": renamed_identical,
        "added": added_details,
        "removed": removed_details,
        "modified": modified_details,
    }


def format_logic_diff_markdown(report: dict) -> str:
    lines = [
        "# 非配置 Lua 业务逻辑差异报告 (`logic-diff`)",
        "",
        f"- 左侧逻辑脚本数：`{report.get('left_logic_files', 0)}` | 右侧逻辑脚本数：`{report.get('right_logic_files', 0)}`",
        f"- 新增模块：`{report.get('added_count', 0)}` | 删除模块：`{report.get('removed_count', 0)}` | 逻辑变更模块：`{report.get('modified_count', 0)}`（另有仅后缀漂移但代码一致 `{report.get('renamed_identical_count', 0)}` 个）",
        "",
    ]

    if report.get("added"):
        lines.extend(["## 新增业务脚本", ""])
        for item in report["added"]:
            lines.append(
                f"- `{item['logical_path']}` ({item['bytes']} bytes) | 函数: {', '.join(item['functions'][:8]) or '无'} | 中文文案示例: {item['chinese_literals'][:6]}"
            )
        lines.append("")

    if report.get("removed"):
        lines.extend(["## 删除业务脚本", ""])
        for item in report["removed"]:
            lines.append(f"- `{item['logical_path']}`")
        lines.append("")

    if report.get("modified"):
        lines.extend(["## 变更业务脚本明细", ""])
        for mod in report["modified"]:
            lines.append(
                f"### `{mod['logical_path']}` (行数 `{mod['lines_old']} -> {mod['lines_new']}`, `+{mod['added_lines_count']} / -{mod['removed_lines_count']}`)"
            )
            if mod["added_functions"]:
                lines.append(f"- 新增函数：`{', '.join(mod['added_functions'])}`")
            if mod["removed_functions"]:
                lines.append(f"- 移除函数：`{', '.join(mod['removed_functions'])}`")
            if mod["changed_functions"]:
                lines.append(f"- 修改函数：`{', '.join(mod['changed_functions'])}`")
            if mod["added_samples"]:
                lines.append("- 代表性新增代码行：")
                for ln in mod["added_samples"][:12]:
                    lines.append(f"  - `+ {ln}`")
            if mod["removed_samples"]:
                lines.append("- 代表性移除代码行：")
                for ln in mod["removed_samples"][:8]:
                    lines.append(f"  - `- {ln}`")
            lines.append("")

    if not (report.get("added") or report.get("removed") or report.get("modified")):
        lines.append("- 两侧非配置 Lua 业务逻辑代码无实质变更。")
    return "\n".join(lines)
