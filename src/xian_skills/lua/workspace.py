"""High-level end-to-end Lua research dataset builder (`xian lua build`).

Implements the authoritative dual-source (`hotfix` > `apk_base`) and dual-arch
(`Lua64` authoritative + `Lua32_only` logical stem delta) pipeline directly from
Warehouse snapshots (`blobs/`) or local directories without manual `materialize`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

from xian_skills.client.sync import inspect_snapshot_completeness, normalize_apk_asset_rel, parse_version_text
from xian_skills.errors import EnvError, XianError
from xian_skills.lua.decompile import decompile_tree
from xian_skills.lua.decrypt import (
    extract_textassets_bytes,
    normalize_lua_identity,
    parse_lj_header,
    sanitize,
    xor_m71,
)
from xian_skills.lua.diagnostics import check_corpus_completeness
from xian_skills.lua.pipeline import build_index, export_tree
from xian_skills.query.ask import build_catalog
from xian_skills.storage.warehouse import Warehouse, latest_complete

WORKSPACE_PIPELINE_VERSION = "2.0"

_ORIGIN_PRIORITY = {
    "hotfix": 0,
    "directory": 1,
    "apk_base": 2,
}


def _iter_snapshot_lua_bundles(warehouse: Warehouse, manifest: dict, tag: str) -> list[dict]:
    """Yield bundle descriptors `{rel, name, origin, raw_loader}` sorted with `hotfix` strictly before `apk_base`."""
    prefix = f"{tag}/"
    items = []
    for entry in manifest.get("files") or []:
        rel = str(entry.get("rel") or "").replace("\\", "/").lstrip("/")
        if not rel.startswith(prefix) or not rel.endswith(".unity3d"):
            continue
        origin = entry.get("origin") or "directory"
        sha = entry.get("sha256") or ""
        blob = warehouse.blob_path(sha)
        if not blob.is_file():
            raise XianError(f"快照 {manifest.get('id')} 缺少 blob 文件：{rel} ({sha})", code=3)
        items.append(
            {
                "rel": rel,
                "name": Path(rel).name,
                "origin": origin,
                "sha256": sha,
                "loader": lambda p=blob: p.read_bytes(),
            }
        )
    items.sort(key=lambda x: (_ORIGIN_PRIORITY.get(x["origin"], 9), x["name"]))
    return items


def _iter_local_lua_bundles(src: Path, apk: Path | None, tag: str) -> tuple[list[dict], str]:
    """Collect Lua bundles for `tag` (`Lua64` or `Lua32`) from a local directory + optional APK(s)."""
    src = Path(src)
    hotfix_root = src
    apk_files: list[Path] = []
    if apk is not None:
        apk_p = Path(apk)
        apk_files = [apk_p] if apk_p.is_file() else sorted(apk_p.glob("*.apk"))
    elif (src / "files").is_dir():
        hotfix_root = src / "files"
        apk_files = sorted(src.glob("*.apk"))

    detected_ver = ""
    ver_txt = hotfix_root / "version.txt"
    if ver_txt.is_file():
        detected_ver = parse_version_text(ver_txt.read_text(encoding="utf-8", errors="replace")).get("current") or ""

    bundles: list[dict] = []
    seen_bundle_names: set[str] = set()

    # Check both `<hotfix_root>/<tag>` and direct `<src>` if user pointed directly at Lua64 dir
    cand_dir = hotfix_root / tag
    if not cand_dir.is_dir() and tag == "Lua64" and src.name.lower() == "lua64":
        cand_dir = src
    elif not cand_dir.is_dir() and tag == "Lua32" and src.name.lower() == "lua32":
        cand_dir = src

    if cand_dir.is_dir():
        for p in sorted(cand_dir.glob("*.unity3d")):
            if not p.is_file():
                continue
            seen_bundle_names.add(p.name)
            bundles.append(
                {
                    "rel": f"{tag}/{p.name}",
                    "name": p.name,
                    "origin": "hotfix" if apk_files else "directory",
                    "sha256": "",
                    "loader": lambda fp=p: fp.read_bytes(),
                }
            )

    for apk_path in apk_files:
        apk_prefix = f"assets/{tag}/"
        with zipfile.ZipFile(apk_path, "r") as zf:
            if not detected_ver:
                try:
                    detected_ver = parse_version_text(zf.read("assets/version.txt").decode("utf-8", "replace")).get("current") or ""
                except KeyError:
                    pass
            for info in zf.infolist():
                norm_rel = normalize_apk_asset_rel(info.filename)
                if not norm_rel.startswith(f"{tag}/") or not norm_rel.endswith(".unity3d"):
                    continue
                bname = Path(norm_rel).name
                if bname in seen_bundle_names:
                    continue
                seen_bundle_names.add(bname)
                raw_bytes = zf.read(info)
                bundles.append(
                    {
                        "rel": norm_rel,
                        "name": bname,
                        "origin": "apk_base",
                        "sha256": "",
                        "loader": lambda data=raw_bytes: data,
                    }
                )

    bundles.sort(key=lambda x: (_ORIGIN_PRIORITY.get(x["origin"], 9), x["name"]))
    return bundles, detected_ver


def unpack_dual_arch_bytecode(
    lua64_bundles: list[dict],
    lua32_bundles: list[dict],
    bytecode_out: Path,
) -> dict:
    """Unpack `Lua64` (authoritative) + `Lua32_only` (logical stem delta), enforcing `hotfix` > `apk_base`."""
    bytecode_out = Path(bytecode_out)
    bytecode_out.mkdir(parents=True, exist_ok=True)

    chosen_records: dict[str, dict] = {}  # key: logical_rel.lower()
    expected_files: dict[str, bytes] = {}  # key: out_rel_posix -> decoded bytes

    stats = {
        "lua64_bundles": 0,
        "lua64_assets_seen": 0,
        "lua64_kept": 0,
        "lua64_apk_overridden_by_hotfix_script": 0,
        "lua64_bundle_failures": 0,
        "lua64_failed_bundles": [],
        "lua32_bundles": 0,
        "lua32_assets_seen": 0,
        "lua32_only_kept": 0,
        "lua32_duplicates_dropped": 0,
        "lua32_bundle_failures": 0,
        "lua32_failed_bundles": [],
        "lj_count": 0,
        "plaintext_count": 0,
        "lua64_content_conflicts": [],
    }

    # Pass 1: Authoritative Lua64 (`hotfix` bundles sorted before `apk_base` bundles)
    lua64_logical_set: set[str] = set()
    for bdesc in lua64_bundles:
        stats["lua64_bundles"] += 1
        try:
            assets = extract_textassets_bytes(bdesc["loader"](), bundle_label=bdesc["name"])
        except Exception as exc:
            stats["lua64_bundle_failures"] += 1
            stats["lua64_failed_bundles"].append({"bundle": bdesc["name"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        for aname, raw in assets:
            stats["lua64_assets_seen"] += 1
            decoded = xor_m71(raw)
            info = parse_lj_header(decoded)
            ident = normalize_lua_identity(info, aname)
            lkey = ident["logical_rel"].lower()
            bc_sha = hashlib.sha256(decoded).hexdigest()
            rel_posix = ident["logical_rel"]
            record_key = lkey
            if lkey in chosen_records:
                existing = chosen_records[lkey]
                # Hotfix already supplied this logical script: drop the stale APK copy.
                if existing["origin"] == "hotfix" and bdesc["origin"] == "apk_base":
                    stats["lua64_apk_overridden_by_hotfix_script"] += 1
                    continue
                if existing["sha256"] == bc_sha:
                    stats["lua64_identical_duplicates_dropped"] = stats.get("lua64_identical_duplicates_dropped", 0) + 1
                    continue
                # Same logical name, different bytes. Keep the larger body on the canonical path.
                sibling_rel = f"{ident['rel_dir']}/{sanitize(ident['logical_leaf'][:-4] + '__' + Path(bdesc['name']).stem)}.lua"
                new_is_larger = len(decoded) > int(existing["size"])
                if new_is_larger:
                    old_rel = existing["rel"]
                    expected_files[sibling_rel] = expected_files.pop(old_rel)
                    existing["rel"] = sibling_rel
                    chosen_records[f"{lkey}#{existing['bundle']}"] = existing
                    rel_posix = ident["logical_rel"]
                else:
                    rel_posix = sibling_rel
                    record_key = f"{lkey}#{bdesc['name']}"
                stats["lua64_content_conflicts"].append(
                    {
                        "logical_rel": ident["logical_rel"],
                        "kept_bundle": bdesc["name"] if new_is_larger else existing["bundle"],
                        "kept_size": len(decoded) if new_is_larger else existing["size"],
                        "other_bundle": existing["bundle"] if new_is_larger else bdesc["name"],
                        "other_size": existing["size"] if new_is_larger else len(decoded),
                    }
                )

            lua64_logical_set.add(lkey)
            is_lj = decoded.startswith(b"\x1bLJ")
            stats["lua64_kept"] += 1
            stats["lj_count" if is_lj else "plaintext_count"] += 1
            expected_files[rel_posix] = decoded
            chosen_records[record_key] = {
                "rel": rel_posix,
                "logical_rel": ident["logical_rel"],
                "module": ident["module"],
                "arch_source": "Lua64",
                "origin": bdesc["origin"],
                "bundle": bdesc["name"],
                "asset_name": aname,
                "raw_chunk_path": ident["raw_chunk_path"],
                "sha256": bc_sha,
                "size": len(decoded),
                "lj": is_lj,
            }

    # Pass 2: Lua32-only delta (`logical_rel` absent from `lua64_logical_set`)
    lua32_seen_in_pass: set[str] = set()
    for bdesc in lua32_bundles:
        stats["lua32_bundles"] += 1
        try:
            assets = extract_textassets_bytes(bdesc["loader"](), bundle_label=bdesc["name"])
        except Exception as exc:
            stats["lua32_bundle_failures"] += 1
            stats["lua32_failed_bundles"].append({"bundle": bdesc["name"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        for aname, raw in assets:
            stats["lua32_assets_seen"] += 1
            decoded = xor_m71(raw)
            info = parse_lj_header(decoded)
            ident = normalize_lua_identity(info, aname)
            lkey = ident["logical_rel"].lower()
            if lkey in lua64_logical_set:
                stats["lua32_duplicates_dropped"] += 1
                continue
            if lkey in lua32_seen_in_pass:
                stats["lua32_duplicates_dropped"] += 1
                continue
            lua32_seen_in_pass.add(lkey)

            rel_posix = ident["logical_rel"]
            is_lj = decoded.startswith(b"\x1bLJ")
            stats["lua32_only_kept"] += 1
            stats["lj_count" if is_lj else "plaintext_count"] += 1
            bc_sha = hashlib.sha256(decoded).hexdigest()
            expected_files[rel_posix] = decoded
            chosen_records[lkey] = {
                "rel": rel_posix,
                "logical_rel": ident["logical_rel"],
                "module": ident["module"],
                "arch_source": "Lua32_only",
                "origin": bdesc["origin"],
                "bundle": bdesc["name"],
                "asset_name": aname,
                "raw_chunk_path": ident["raw_chunk_path"],
                "sha256": bc_sha,
                "size": len(decoded),
                "lj": is_lj,
            }

    # Incrementally sync `bytecode_out` on disk and remove stale bytecode files
    written = unchanged = stale_removed = 0
    prev_manifest_path = bytecode_out / "bytecode_manifest.json"
    prev_hashes: dict[str, str] = {}
    if prev_manifest_path.is_file():
        try:
            pm = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
            for item in pm.get("files") or []:
                if item.get("rel") and item.get("sha256"):
                    prev_hashes[item["rel"]] = item["sha256"]
        except Exception:
            prev_hashes = {}

    for existing in list(bytecode_out.rglob("*.lua")):
        if not existing.is_file():
            continue
        rel_ex = existing.relative_to(bytecode_out).as_posix()
        if rel_ex not in expected_files:
            existing.unlink(missing_ok=True)
            stale_removed += 1

    known_hashes: dict[str, str] = {}
    records_list = sorted(chosen_records.values(), key=lambda r: r["rel"])
    for rec in records_list:
        rel_posix = rec["rel"]
        data = expected_files[rel_posix]
        known_hashes[rel_posix] = rec["sha256"]
        out_file = bytecode_out / Path(rel_posix)
        if prev_hashes.get(rel_posix) == rec["sha256"] and out_file.is_file() and out_file.stat().st_size == len(data):
            unchanged += 1
            continue
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_bytes(data)
        written += 1

    stats["bytecode_written"] = written
    stats["bytecode_unchanged"] = unchanged
    stats["bytecode_stale_removed"] = stale_removed

    prev_manifest_path.write_text(
        json.dumps(
            {
                "pipeline_version": WORKSPACE_PIPELINE_VERSION,
                "stats": stats,
                "files": records_list,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"stats": stats, "known_hashes": known_hashes}


def build_lua_workspace(
    *,
    warehouse: Warehouse | None = None,
    channel: str = "official",
    snapshot: str = "latest",
    src: Path | None = None,
    apk: Path | None = None,
    version: str = "",
    output: Path | None = None,
    decompiler: Path | None = None,
    workers: int = 0,
    include_constants: bool = False,
) -> dict:
    """End-to-end build: snapshot/dir -> dual-arch unpack -> cached decompile -> config_lua tables -> index + catalog."""
    snap_manifest = None
    snap_completeness = None
    shared_dec_cache = None
    shared_tab_cache = None

    if warehouse is not None:
        warehouse.ensure()
        shared_dec_cache = warehouse.root / "cache" / "lua_decompile"
        shared_tab_cache = warehouse.root / "cache" / "lua_tables"

    if src is not None:
        lua64_bundles, detected_ver = _iter_local_lua_bundles(src, apk, "Lua64")
        lua32_bundles, detected_ver32 = _iter_local_lua_bundles(src, apk, "Lua32")
        final_version = version or detected_ver or detected_ver32 or "local"
        snap_id = f"local_{final_version}"
        if not lua64_bundles and not lua32_bundles:
            raise XianError(f"在 {src} 中没有找到 Lua64 或 Lua32 的 .unity3d 资源包。", code=1)
    else:
        if warehouse is None:
            raise XianError("构建需要提供 Warehouse 快照或 --src 本地客户端目录。", code=1)
        if snapshot == "latest":
            snap_manifest = latest_complete(warehouse, channel) or warehouse.latest_snapshot(channel)
            if snap_manifest is None:
                raise XianError(
                    f"渠道 {channel} 尚无本地快照。请先运行 `xian client sync --channel {channel} --yes` 或 `xian client import-dir`。",
                    code=2,
                )
        else:
            snap_manifest = warehouse.read_snapshot(channel, snapshot)
        snap_id = snap_manifest["id"]
        final_version = version or snap_manifest.get("version") or "unknown"
        snap_completeness = inspect_snapshot_completeness(snap_manifest)
        lua64_bundles = _iter_snapshot_lua_bundles(warehouse, snap_manifest, "Lua64")
        lua32_bundles = _iter_snapshot_lua_bundles(warehouse, snap_manifest, "Lua32")
        if not lua64_bundles and not lua32_bundles:
            raise XianError(f"快照 {channel}/{snap_id} 中不含任何 Lua64/Lua32 包（可能是局部 --include 快照）。", code=2)

    if output is not None:
        out_root = Path(output)
    elif warehouse is not None:
        safe_tag = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in snap_id)
        out_root = warehouse.root / "lua" / channel / safe_tag
    else:
        raise XianError("未指定输出目录 --output。", code=1)

    bc_dir = out_root / "bytecode"
    src_dir = out_root / "src"
    tables_dir = out_root / "tables"
    index_dir = out_root / "index"
    catalog_dir = out_root / "catalog"

    unpack_res = unpack_dual_arch_bytecode(lua64_bundles, lua32_bundles, bc_dir)
    dec_res = decompile_tree(
        bc_dir,
        src_dir,
        decompiler or Path(""),
        workers=workers,
        clean_stale=True,
        shared_cache_dir=shared_dec_cache,
        known_hashes=unpack_res["known_hashes"],
    )
    tab_res = export_tree(
        src_dir,
        tables_dir,
        include_non_config=False,
        clean_stale=True,
        workers=workers,
        shared_cache_dir=shared_tab_cache,
    )
    idx_res = build_index(
        src_dir,
        tables_dir,
        index_dir,
        constants_root=bc_dir if include_constants else None,
    )
    provenance = {
        "channel": channel,
        "version": final_version,
        "snapshot": snap_id,
    }
    cat_res = build_catalog(tables_dir, catalog_dir, provenance)

    # Mirror latest index & catalog under `<warehouse>/indexes/<channel>/` for predictable discovery & MCP access
    stable_index_dir = None
    if warehouse is not None and channel in ("official", "zhengdao"):
        stable_dir = warehouse.root / "indexes" / channel
        stable_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("master_index.json", "function_index.json", "constants_index.json"):
            src_f = index_dir / fname
            if src_f.is_file():
                shutil.copyfile(src_f, stable_dir / fname)
        if (catalog_dir / "catalog.json").is_file():
            shutil.copyfile(catalog_dir / "catalog.json", stable_dir / "catalog.json")
        (stable_dir / "pointer.json").write_text(
            json.dumps(
                {
                    "channel": channel,
                    "version": final_version,
                    "snapshot": snap_id,
                    "workspace_dir": str(out_root),
                    "lua_src_dir": str(src_dir),
                    "tables_dir": str(tables_dir),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        stable_index_dir = str(stable_dir)

    completeness = check_corpus_completeness(src_dir, tables_dir)
    warnings: list[str] = []
    if snap_completeness and snap_completeness.get("warnings"):
        warnings.extend(snap_completeness["warnings"])
    if completeness.get("warnings"):
        warnings.extend(completeness["warnings"])
    unpack_failures = int(unpack_res["stats"].get("lua64_bundle_failures") or 0) + int(unpack_res["stats"].get("lua32_bundle_failures") or 0)
    if unpack_failures:
        warnings.append(f"有 {unpack_failures} 个 Lua 包解包失败，本次结果不能标成完整客户端。")
    conflicts = unpack_res["stats"].get("lua64_content_conflicts") or []
    if conflicts:
        warnings.append(
            f"有 {len(conflicts)} 个逻辑名对应两份不同字节码，已保留较大的那一份，较小的一份未作为该表导出。"
        )
    dropped_larger = int(tab_res.get("dropped_larger_count") or 0)
    if dropped_larger:
        warnings.append(f"有 {dropped_larger} 个较大的同名脚本没有被导出，本次结果不完整。")
    if dec_res.get("fail", 0) > 0:
        warnings.append(f"存在 {dec_res['fail']} 个字节码文件反编译失败，详见 {src_dir / 'decompile_failures.json'}。")

    report = {
        "ok": (
            dec_res.get("fail", 0) == 0
            and tab_res.get("fail", 0) == 0
            and unpack_failures == 0
            and dropped_larger == 0
        ),
        "channel": channel,
        "version": final_version,
        "snapshot": snap_id,
        "output_dir": str(out_root),
        "paths": {
            "bytecode": str(bc_dir),
            "lua_src": str(src_dir),
            "tables": str(tables_dir),
            "index": str(index_dir),
            "catalog": str(catalog_dir),
            "stable_channel_index": stable_index_dir,
        },
        "unpack": unpack_res["stats"],
        "decompile": dec_res,
        "tables": tab_res,
        "index": {k: v for k, v in idx_res.items() if k != "completeness"},
        "catalog": cat_res,
        "snapshot_completeness": snap_completeness,
        "corpus_completeness": completeness,
        "warnings": warnings,
    }
    (out_root / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
