"""Turn decompiled config Lua into JSON (strictly scoped to config_lua by default) and build rich indexes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.lua import table_parser
from xian_skills.lua.decrypt import normalize_logical_leaf
from xian_skills.lua.lj_constants import dump_file, to_jsonable

TABLE_PARSER_VERSION = "2.1"
EXPORT_PIPELINE_VERSION = "2.0"

RE_FUNC = re.compile(r"^\s*(?:local\s+)?function\s+([A-Za-z_][\w\.:_]*)\s*\(")
RE_FUNC2 = re.compile(r"^\s*(?:local\s+)?([A-Za-z_][\w\.]*)\s*=\s*function\s*\(")
RE_DECLARE_MODULE = re.compile(r'\bdeclare_module\s*\(\s*["\']([^"\']+)["\']\s*\)')
RE_REQUIRE = re.compile(r'\b(?:require|rerequire)\s*\(\s*["\']([^"\']+)["\']\s*\)')
RE_LOADSCRIPT = re.compile(r'\bloadscript\s*\(\s*["\']([^"\']+)["\']\s*\)')
RE_CHUNKNAME = re.compile(r"^\ufeff?--\s*chunkname:\s*@([^\r\n]+)")
RE_RUNTIME_TABLE = re.compile(
    r"\b(?:function\b|for\s+\w+|while\s+|rerequire\s*\(|loadscript\s*\(|setmetatable\s*\(|require\s*\()"
)
RE_PART_PATTERN = re.compile(r'string\.format\(\s*"([^"]*_part%d[^"]*)"')
RE_SHARD_LEAF = re.compile(r"^(?P<base>.+)_part(?P<idx>\d+)\.lua$", re.I)

NON_CONFIG_LUA_DIRS = frozenset(
    {
        "managers",
        "window",
        "controls",
        "messages",
        "status",
        "object",
        "server",
        "server_net",
        "autoupdate",
        "base",
        "common",
        "tolua",
        "protobuf",
        "socket",
        "jit",
        "sequence",
        "config_sequence",
        "mock_tool",
        "unknown",
    }
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_table_cache_key(lua_sha256: str, apply_defaults: bool, unpack_packed: bool) -> str:
    raw = f"{lua_sha256}|{TABLE_PARSER_VERSION}|{EXPORT_PIPELINE_VERSION}|{int(apply_defaults)}|{int(unpack_packed)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def parse_shard_info(filename: str) -> tuple[str | None, int | None]:
    leaf = normalize_logical_leaf(filename[:-5] if filename.endswith(".json") else filename)
    m = RE_SHARD_LEAF.match(leaf)
    if not m:
        return None, None
    return m.group("base"), int(m.group("idx"))


def detect_non_config_module(path: Path) -> str | None:
    """Detect if a `.lua` file belongs to a non-config logic module via `-- chunkname` or `declare_module`."""
    try:
        with path.open("rb") as fh:
            head = fh.read(768).decode("utf-8", errors="replace")
    except OSError:
        return None
    m_chunk = RE_CHUNKNAME.match(head)
    if m_chunk:
        raw_chunk = m_chunk.group(1).replace("/", "\\").lstrip("\\")
        top = raw_chunk.split("\\", 1)[0].strip()
        if top and top.lower() != "config_lua":
            return top
    m_decl = RE_DECLARE_MODULE.search(head)
    if m_decl:
        return f"declare_module:{m_decl.group(1)}"
    return None


def simplify(obj):
    if isinstance(obj, dict):
        return {str(key): simplify(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [simplify(value) for value in obj]
    if isinstance(obj, float) and obj.is_integer() and abs(obj) < 2**53:
        return int(obj)
    return obj


def _inspect_source_status(path: Path, entries: int) -> tuple[str, str | None, str | None]:
    if entries > 0:
        return "nonempty", None, None
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "empty", None, None
    if RE_RUNTIME_TABLE.search(src):
        part_match = RE_PART_PATTERN.search(src)
        part_pattern = part_match.group(1) if part_match else None
        hint = "此表在客户端中由运行时逻辑或分片延迟加载（如 *_partN）动态生成；静态字面量导表不执行游戏 Lua 代码，顶层记录数为 0。"
        return "runtime_generated", part_pattern, hint
    return "empty", None, None


def collect_table_fields(data: object) -> list[str]:
    """Collect the complete union of field names across ALL records in a table (handles sparse schemas)."""
    seen: dict[str, None] = {}
    if isinstance(data, dict):
        values_iter = data.values()
    elif isinstance(data, list):
        values_iter = data
    else:
        return []
    for row in values_iter:
        if isinstance(row, dict):
            for k in row.keys():
                ks = str(k)
                if ks not in seen:
                    seen[ks] = None
    return list(seen.keys())


def export_table(
    path: Path,
    dest: Path,
    apply_defaults: bool = True,
    unpack_packed: bool = True,
    *,
    include_non_config: bool = False,
) -> dict:
    path = Path(path)
    dest = Path(dest)
    if not path.is_file():
        raise XianError(f"没有 Lua 文件：{path}")

    if not include_non_config:
        non_cfg = detect_non_config_module(path)
        if non_cfg:
            return {
                "ok": False,
                "skipped": True,
                "non_config_module": non_cfg,
                "data_status": "logic_skipped",
                "err": f"non_config_module:{non_cfg}",
                "src": str(path),
            }

    table, parser = table_parser.load(path, apply_defaults=apply_defaults, unpack_packed=unpack_packed)
    if table is None or not isinstance(table, (dict, list)):
        return {"ok": False, "skipped": True, "data_status": "logic_skipped", "err": "no_table_returned", "src": str(path)}

    dest.parent.mkdir(parents=True, exist_ok=True)
    entries = len(table) if hasattr(table, "__len__") else 0
    data_status, part_pattern, runtime_hint = _inspect_source_status(path, entries)
    shard_group, shard_idx = parse_shard_info(path.name)
    simplified = simplify(table)

    payload = {
        "source": str(path),
        "logical_table": normalize_logical_leaf(path.name),
        "entries": entries,
        "data_status": data_status,
        "has_defaults": bool(getattr(parser, "defaults", None)),
        "key2idx": len(getattr(parser, "key2idx", {}) or {}),
        "data": simplified,
    }
    if shard_group is not None:
        payload["shard_group"] = shard_group
        payload["shard_index"] = shard_idx
    if part_pattern:
        payload["part_pattern"] = part_pattern
    if runtime_hint:
        payload["runtime_hint"] = runtime_hint

    dest.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    result = {
        "ok": True,
        "src": str(path),
        "dst": str(dest),
        "entries": entries,
        "data_status": data_status,
        "out_size": dest.stat().st_size,
    }
    if shard_group is not None:
        result["shard_group"] = shard_group
        result["shard_index"] = shard_idx
    if part_pattern:
        result["part_pattern"] = part_pattern
    return result


def _discover_export_candidates(src: Path, include_non_config: bool) -> tuple[list[tuple[Path, str, str]], int]:
    """Return `[(lua_path, out_rel_json, arch_hint)]` and count of directory-level skipped non-config files."""
    if src.is_file():
        return [(src, src.name + ".json", "single")], 0

    if not include_non_config:
        # Case 1: Dual-arch decompiled root containing `Lua64/config_lua` and/or `Lua32/config_lua`
        lua64_cfg = src / "Lua64" / "config_lua"
        lua32_cfg = src / "Lua32" / "config_lua"
        if lua64_cfg.is_dir() or lua32_cfg.is_dir():
            chosen: list[tuple[Path, str, str]] = []
            seen_stems: set[str] = set()
            if lua64_cfg.is_dir():
                for p in sorted(lua64_cfg.glob("*.lua")):
                    if not p.is_file():
                        continue
                    stem = normalize_logical_leaf(p.name)
                    seen_stems.add(stem.lower())
                    chosen.append((p, f"{stem}.json", "Lua64"))
            if lua32_cfg.is_dir():
                for p in sorted(lua32_cfg.glob("*.lua")):
                    if not p.is_file():
                        continue
                    stem = normalize_logical_leaf(p.name)
                    if stem.lower() in seen_stems:
                        continue
                    seen_stems.add(stem.lower())
                    chosen.append((p, f"{stem}.json", "Lua32_only"))
            total_lua = sum(1 for p in src.rglob("*.lua") if p.is_file())
            return chosen, max(0, total_lua - len(chosen))

        # Case 2: Unified decompiled root containing `config_lua/` alongside `managers/`, `window/`, etc.
        direct_cfg = src / "config_lua"
        if direct_cfg.is_dir():
            chosen = []
            for p in sorted(direct_cfg.rglob("*.lua")):
                if not p.is_file():
                    continue
                stem = normalize_logical_leaf(p.name)
                chosen.append((p, f"{stem}.json", "config_lua"))
            total_lua = sum(1 for p in src.rglob("*.lua") if p.is_file())
            return chosen, max(0, total_lua - len(chosen))

    # Case 3: Direct `config_lua` directory or custom directory (still guarded per-file by `detect_non_config_module`)
    chosen = []
    dir_skipped = 0
    for path in sorted(src.rglob("*.lua")):
        if not path.is_file():
            continue
        rel_parts_lower = {part.lower() for part in path.relative_to(src).parts[:-1]}
        if not include_non_config and (rel_parts_lower & NON_CONFIG_LUA_DIRS):
            dir_skipped += 1
            continue
        rel_json = path.relative_to(src).with_suffix(path.suffix + ".json").as_posix()
        chosen.append((path, rel_json, "direct"))
    return chosen, dir_skipped


def _load_tables_cache(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("entries"), dict):
            return loaded["entries"]
    except Exception:
        pass
    return {}


def _save_tables_cache(path: Path, entries: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "parser_version": TABLE_PARSER_VERSION,
        "pipeline_version": EXPORT_PIPELINE_VERSION,
        "entries": entries,
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def export_tree(
    src: Path,
    dest: Path,
    *,
    include_non_config: bool = False,
    clean_stale: bool = True,
    workers: int = 0,
    shared_cache_dir: Path | None = None,
) -> dict:
    src = Path(src)
    dest = Path(dest)
    if not src.exists():
        raise XianError(f"输入不存在：{src}")

    if workers <= 0:
        workers = min(8, max(2, os.cpu_count() or 4))

    candidates, dir_non_config_skipped = _discover_export_candidates(src, include_non_config)
    seen_rel: dict[str, tuple[Path, str]] = {}
    unique_candidates: list[tuple[Path, str, str]] = []
    logical_collisions: list[dict] = []
    for lua_path, rel_json, arch in candidates:
        previous = seen_rel.get(rel_json)
        if previous is not None:
            prev_path, prev_arch = previous
            prev_size = prev_path.stat().st_size if prev_path.is_file() else 0
            new_size = lua_path.stat().st_size if lua_path.is_file() else 0
            if new_size > prev_size:
                kept_path, skipped_path, kept_arch = lua_path, prev_path, arch
                seen_rel[rel_json] = (lua_path, arch)
                unique_candidates = [item for item in unique_candidates if item[1] != rel_json]
                unique_candidates.append((lua_path, rel_json, arch))
            else:
                kept_path, skipped_path, kept_arch = prev_path, lua_path, prev_arch
            logical_collisions.append(
                {
                    "rel": rel_json,
                    "kept": str(kept_path),
                    "skipped": str(skipped_path),
                    "kept_bytes": kept_path.stat().st_size if kept_path.is_file() else 0,
                    "skipped_bytes": skipped_path.stat().st_size if skipped_path.is_file() else 0,
                    "kept_arch": kept_arch,
                }
            )
            continue
        seen_rel[rel_json] = (lua_path, arch)
        unique_candidates.append((lua_path, rel_json, arch))
    candidates = unique_candidates
    cache_file = dest / ".tables_cache.json"
    prev_cache = _load_tables_cache(cache_file) if src.is_dir() else {}
    next_cache: dict[str, dict] = {}

    ok = nonempty = runtime_generated = empty = skipped = non_config_skipped = fail = 0
    cached_reused = reexported_changed = 0
    non_config_skipped += dir_non_config_skipped
    skipped += dir_non_config_skipped

    errors: list[dict] = []
    pending: list[tuple[Path, str, Path, str, str]] = []
    expected_out_rels: set[str] = set()

    for lua_path, rel_json, _arch in candidates:
        out_path = dest / Path(rel_json)
        lua_sha = _sha256_file(lua_path)
        ckey = compute_table_cache_key(lua_sha, True, True)
        prev = prev_cache.get(rel_json)

        if prev and prev.get("cache_key") == ckey:
            if prev.get("skipped"):
                skipped += 1
                if prev.get("non_config_module"):
                    non_config_skipped += 1
                cached_reused += 1
                next_cache[rel_json] = prev
                continue
            if out_path.is_file() and out_path.stat().st_size == prev.get("out_size") and out_path.stat().st_size > 0:
                ok += 1
                st = prev.get("data_status")
                if st == "runtime_generated":
                    runtime_generated += 1
                elif st == "empty":
                    empty += 1
                else:
                    nonempty += 1
                cached_reused += 1
                expected_out_rels.add(rel_json)
                next_cache[rel_json] = prev
                continue

        if shared_cache_dir is not None:
            shared_json = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.json"
            shared_meta = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.meta.json"
            if shared_json.is_file() and shared_meta.is_file():
                try:
                    smeta = json.loads(shared_meta.read_text(encoding="utf-8"))
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(shared_json, out_path)
                    out_sz = out_path.stat().st_size
                    ok += 1
                    st = smeta.get("data_status")
                    if st == "runtime_generated":
                        runtime_generated += 1
                    elif st == "empty":
                        empty += 1
                    else:
                        nonempty += 1
                    if prev is not None:
                        reexported_changed += 1
                    cached_reused += 1
                    expected_out_rels.add(rel_json)
                    next_cache[rel_json] = {
                        "cache_key": ckey,
                        "lua_sha256": lua_sha,
                        "out_size": out_sz,
                        "entries": smeta.get("entries", 0),
                        "data_status": st,
                        "skipped": False,
                    }
                    continue
                except Exception:
                    pass

        if prev is not None or out_path.is_file():
            reexported_changed += 1
        pending.append((lua_path, rel_json, out_path, lua_sha, ckey))

    def _export_one(item: tuple[Path, str, Path, str, str]) -> tuple[str, str, str, dict]:
        lua_path, rel_json, out_path, lua_sha, ckey = item
        try:
            rec = export_table(lua_path, out_path, include_non_config=include_non_config)
        except SyntaxError as exc:
            rec = {
                "ok": False,
                "skipped": True,
                "data_status": "logic_skipped",
                "src": str(lua_path),
                "err": f"SyntaxError: {exc}",
            }
        except Exception as exc:
            rec = {
                "ok": False,
                "skipped": False,
                "src": str(lua_path),
                "err": f"{type(exc).__name__}: {exc}",
            }
        return rel_json, lua_sha, ckey, rec

    if pending:
        use_threads = len(pending) >= 8 and workers > 1
        if use_threads:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_export_one, item) for item in pending]
                results = [f.result() for f in as_completed(futures)]
        else:
            results = [_export_one(item) for item in pending]

        for rel_json, lua_sha, ckey, record in results:
            if record.get("ok"):
                ok += 1
                status = record.get("data_status")
                if status == "runtime_generated":
                    runtime_generated += 1
                elif status == "empty":
                    empty += 1
                else:
                    nonempty += 1
                expected_out_rels.add(rel_json)
                next_cache[rel_json] = {
                    "cache_key": ckey,
                    "lua_sha256": lua_sha,
                    "out_size": record.get("out_size", 0),
                    "entries": record.get("entries", 0),
                    "data_status": status,
                    "skipped": False,
                }
                if shared_cache_dir is not None and record.get("dst"):
                    shared_json = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.json"
                    shared_meta = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.meta.json"
                    if not shared_json.is_file():
                        try:
                            shared_json.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(record["dst"], shared_json)
                            shared_meta.write_text(
                                json.dumps({"entries": record.get("entries", 0), "data_status": status}, ensure_ascii=False),
                                encoding="utf-8",
                            )
                        except OSError:
                            pass
            elif record.get("skipped"):
                skipped += 1
                if record.get("non_config_module"):
                    non_config_skipped += 1
                next_cache[rel_json] = {
                    "cache_key": ckey,
                    "lua_sha256": lua_sha,
                    "skipped": True,
                    "non_config_module": record.get("non_config_module"),
                    "data_status": "logic_skipped",
                }
            else:
                fail += 1
                errors.append(record)

    # Clean stale `.json` files in `dest` (deleted tables, renamed tables, or previously mis-exported manager tables)
    stale_removed = 0
    if clean_stale and src.is_dir() and dest.is_dir():
        for existing in list(dest.rglob("*.json")):
            if not existing.is_file() or existing.name.startswith("."):
                continue
            rel_existing = existing.relative_to(dest).as_posix()
            if rel_existing not in expected_out_rels:
                existing.unlink(missing_ok=True)
                stale_removed += 1

    if src.is_dir():
        _save_tables_cache(cache_file, next_cache)

    return {
        "ok": ok,
        "nonempty": nonempty,
        "runtime_generated": runtime_generated,
        "empty": empty,
        "skipped": skipped,
        "logic_skipped": skipped,
        "non_config_module_skipped": non_config_skipped,
        "cached_reused": cached_reused,
        "reexported_changed": reexported_changed,
        "stale_removed": stale_removed,
        "fail": fail,
        "logical_collisions": len(logical_collisions),
        "logical_collision_sample": logical_collisions[:10],
        "dropped_larger_count": sum(
            1 for item in logical_collisions if int(item.get("skipped_bytes") or 0) > int(item.get("kept_bytes") or 0)
        ),
        "parser_version": TABLE_PARSER_VERSION,
        "pipeline_version": EXPORT_PIPELINE_VERSION,
        "completeness_note": (
            "默认仅导出 config_lua 配置表（自动识别并隔离 managers/window 等业务模块），静态导表不执行游戏 Lua 代码。"
            "ok 包含非空配置表 (nonempty)、运行时生成/分片主表 (runtime_generated) 和空表 (empty)；非表逻辑代码记入 skipped。"
        ),
        "errors": errors[:20],
    }


def dump_constants(path: Path) -> dict:
    path = Path(path)
    if path.is_file():
        return to_jsonable(dump_file(path))
    if not path.is_dir():
        raise XianError(f"字节码路径不存在：{path}")
    files_out = []
    ok = fail = plain = 0
    total_strings = 0
    for child in sorted(path.rglob("*.lua")):
        if not child.is_file() or child.name.startswith("."):
            continue
        res = to_jsonable(dump_file(child))
        rel = child.relative_to(path).as_posix()
        err = res.get("error")
        if err == "not luajit":
            plain += 1
            continue
        if err:
            fail += 1
            files_out.append({"rel": rel, "error": err, "strings": [], "numbers": []})
            continue
        ok += 1
        strs = res.get("strings") or []
        total_strings += len(strs)
        files_out.append(
            {
                "rel": rel,
                "strings": strs,
                "numbers": res.get("numbers") or [],
            }
        )
    return {
        "mode": "directory",
        "ok": ok,
        "plain_skipped": plain,
        "fail": fail,
        "total_strings": total_strings,
        "files": files_out,
    }


def _scan_lua_functions_and_deps(text: str) -> dict:
    funcs: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        m = RE_FUNC.match(line) or RE_FUNC2.match(line)
        if m:
            funcs.append({"name": m.group(1), "line": lineno})
    m_mod = RE_DECLARE_MODULE.search(text[:2048])
    declared_module = m_mod.group(1) if m_mod else None
    requires = sorted(set(RE_REQUIRE.findall(text)))
    loadscripts = sorted(set(RE_LOADSCRIPT.findall(text)))
    return {
        "funcs": funcs,
        "declared_module": declared_module,
        "requires": requires,
        "loadscripts": loadscripts,
    }


def build_index(
    lua_root: Path | None,
    table_root: Path | None,
    dest: Path,
    *,
    constants_root: Path | None = None,
) -> dict:
    lua_root = Path(lua_root) if lua_root else None
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    files = []
    functions: dict[str, list[str]] = {}
    function_details: dict[str, list[dict]] = {}
    modules_map: dict[str, str] = {}

    if lua_root and lua_root.is_dir():
        for path in sorted(lua_root.rglob("*.lua")):
            if "_decompile_tmp" in path.parts or path.name.startswith("."):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            rel = path.relative_to(lua_root).as_posix()
            scanned = _scan_lua_functions_and_deps(text)
            f_list = scanned["funcs"]
            file_rec: dict = {
                "rel": rel,
                "logical_leaf": normalize_logical_leaf(path.name),
                "bytes": path.stat().st_size,
                "funcs": len(f_list),
            }
            if scanned["declared_module"]:
                file_rec["declared_module"] = scanned["declared_module"]
                modules_map[scanned["declared_module"]] = rel
            if scanned["requires"]:
                file_rec["requires"] = scanned["requires"]
            if scanned["loadscripts"]:
                file_rec["loadscripts"] = scanned["loadscripts"]
            files.append(file_rec)

            for fn_item in f_list:
                fname = fn_item["name"]
                lineno = fn_item["line"]
                loc_str = f"{rel}:{lineno}"
                functions.setdefault(fname, [])
                if loc_str not in functions[fname]:
                    functions[fname].append(loc_str)
                function_details.setdefault(fname, []).append({"file": rel, "line": lineno})

    tables = []
    shard_groups: dict[str, list[str]] = {}
    if table_root and Path(table_root).is_dir():
        for path in sorted(Path(table_root).rglob("*.json")):
            if path.name.startswith(".") or path.name.startswith("_") or path.name in {"catalog.json", "master_index.json", "function_index.json"}:
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
            fields = collect_table_fields(data)
            entries = (
                payload.get("entries")
                if isinstance(payload, dict) and "entries" in payload
                else (len(data) if isinstance(data, (dict, list)) else 0)
            )
            data_status = (payload.get("data_status") if isinstance(payload, dict) else None) or (
                "nonempty" if entries else "empty"
            )
            rel = path.relative_to(table_root).as_posix()
            s_group, s_idx = parse_shard_info(path.name)
            row_info: dict = {
                "rel": rel,
                "logical_table": normalize_logical_leaf(path.name[:-5] if path.name.endswith(".json") else path.name),
                "entries": entries,
                "data_status": data_status,
                "fields": fields,
            }
            if s_group:
                row_info["shard_group"] = s_group
                row_info["shard_index"] = s_idx
                shard_groups.setdefault(s_group, []).append(rel)
            if isinstance(payload, dict) and payload.get("part_pattern"):
                row_info["part_pattern"] = payload["part_pattern"]
            tables.append(row_info)

    constants_count = 0
    if constants_root and Path(constants_root).is_dir():
        dumped = dump_constants(Path(constants_root))
        (dest / "constants_index.json").write_text(json.dumps(dumped, ensure_ascii=False), encoding="utf-8")
        constants_count = dumped.get("ok", 0)

    from xian_skills.lua.diagnostics import check_corpus_completeness

    completeness = check_corpus_completeness(lua_root, Path(table_root) if table_root else None)

    master = {
        "files": files,
        "modules": modules_map,
        "tables": tables,
        "shard_groups": shard_groups,
        "completeness": completeness,
    }
    (dest / "master_index.json").write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
    (dest / "function_index.json").write_text(json.dumps(functions, ensure_ascii=False), encoding="utf-8")
    return {
        "lua_files": len(files),
        "modules": len(modules_map),
        "functions": len(functions),
        "tables": len(tables),
        "shard_groups": len(shard_groups),
        "constants_files": constants_count,
        "completeness": completeness,
        "dir": str(dest),
    }
