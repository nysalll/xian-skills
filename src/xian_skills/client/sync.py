"""Client discovery, version reading, dual-source (APK + hotfix) merge, and snapshot sync."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shlex
import zipfile
from pathlib import Path

from xian_skills.device.adb import Adb
from xian_skills.errors import EnvError, NeedConfirm, XianError
from xian_skills.storage.warehouse import (
    Warehouse,
    diff_manifests,
    import_tree,
    latest_complete,
    md5_file,
    utc_stamp,
)

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")

# Third-party SDK / DRM / certificate files inside APK assets/ that are not game research data.
_APK_EXCLUDED_TOP_DIRS = frozenset({"ijm_lib", "gdt_plugin", "nim", "bin"})
_APK_EXCLUDED_PREFIXES = (
    "ijiami",
    "ijmdal",
    "grs_",
    "hms",
    "keystore_",
)
_APK_EXCLUDED_SUFFIXES = (".cert.pem", ".bks", ".ajm")

# External `/sdcard/Android/data/<pkg>/files/` subtrees or personal cache files to exclude by default:
# - SDK ad/crash/CS caches waste sync IO and are unrelated to game client assets.
# - `save_data_<uid>_U<RID>.lua` and `gang_photo_*` contain personal player/gang identifiers.
_EXTERNAL_EXCLUDED_TOP_DIRS = frozenset(
    {
        ".pangle_d",
        "com.qiyukf.unicorn",
        "necrash",
        "unity",
        "download",
    }
)


def sh_quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def parse_pm_paths(text: str) -> list[str]:
    """Extract all APK paths returned by `pm path <package>` (supports single base.apk and Split APKs)."""
    paths: list[str] = []
    seen: set[str] = set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line.startswith("package:"):
            continue
        apk = line.split(":", 1)[1].strip()
        if apk and apk not in seen:
            seen.add(apk)
            paths.append(apk)
    # Ensure base.apk comes first if splits are present
    paths.sort(key=lambda p: (0 if p.endswith("/base.apk") or p.endswith("\\base.apk") else 1, p))
    return paths


def parse_version_text(text: str) -> dict:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if line:
            lines.append(line)
    current = ""
    for line in reversed(lines):
        if _VERSION_RE.match(line) or re.match(r"^\d+\.\d+", line):
            current = line
            break
    if not current and lines:
        current = lines[-1]
    return {
        "current_version": current,
        "current": current,
        "version_txt_line_count": len(lines),
        "history_count": len(lines),
        "history_tail": lines[-5:],
        "note": "version_txt_line_count 是客户端 version.txt 里的历史行数，不是本机快照份数。",
    }


def remote_roots(package: str) -> list[str]:
    return [
        f"/sdcard/Android/data/{package}/files",
        f"/storage/emulated/0/Android/data/{package}/files",
    ]


def shell_ok(result) -> bool:
    text = ((result.stdout or "") + (result.stderr or "")).lower()
    if result.returncode != 0:
        return False
    if "no such file" in text or "permission denied" in text or "not found" in text:
        return False
    return True


def _safe_rel(rel: str) -> str:
    cleaned = (rel or "").strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    if not cleaned or cleaned.startswith("/") or ":" in cleaned or ".." in Path(cleaned).parts:
        return ""
    return cleaned


def normalize_apk_asset_rel(entry_name: str) -> str:
    """Map an APK zip entry `assets/<rel>` to client relative path `<rel>`, filtering non-game SDK/DRM blobs."""
    norm = (entry_name or "").replace("\\", "/").lstrip("/")
    if not norm.startswith("assets/") or norm.endswith("/"):
        return ""
    rel = _safe_rel(norm[len("assets/") :])
    if not rel:
        return ""
    parts = rel.split("/")
    top_lower = parts[0].lower()
    name_lower = parts[-1].lower()
    if top_lower in _APK_EXCLUDED_TOP_DIRS:
        return ""
    if any(top_lower.startswith(pref) or name_lower.startswith(pref) for pref in _APK_EXCLUDED_PREFIXES):
        return ""
    if any(name_lower.endswith(suf) for suf in _APK_EXCLUDED_SUFFIXES):
        return ""
    return rel


def is_excluded_external_file(rel: str) -> tuple[bool, str]:
    """Check if an external `files/` path is an ad/crash SDK cache or personal local save file."""
    clean = _safe_rel(rel)
    if not clean:
        return True, "invalid_rel"
    parts = clean.split("/")
    top_lower = parts[0].lower()
    name_lower = parts[-1].lower()
    if top_lower in _EXTERNAL_EXCLUDED_TOP_DIRS or top_lower.startswith("pangle_"):
        return True, "sdk_cache"
    if len(parts) == 1:
        if name_lower.startswith("save_data_") and name_lower.endswith(".lua"):
            return True, "personal_save_data"
        if name_lower.startswith("gang_photo_") or name_lower.startswith("social_share."):
            return True, "personal_social_cache"
    return False, ""


def discover_client(adb: Adb, channels: dict) -> dict:
    ident = adb.identity()
    tcpdump_probe = adb.shell(
        "command -v tcpdump || ls /system/xbin/tcpdump /system/bin/tcpdump /data/local/tmp/tcpdump 2>/dev/null",
        timeout=15,
    )
    tcpdump_path = ""
    for ln in (tcpdump_probe.stdout or "").splitlines():
        cand = ln.strip()
        if cand and "tcpdump" in cand and "not found" not in cand.lower() and "no such" not in cand.lower():
            tcpdump_path = cand
            break

    found = []
    for name, spec in channels.items():
        package = spec["package"]
        path_result = adb.shell(f"pm path {shlex.quote(package)}", timeout=20)
        apk_paths = parse_pm_paths(path_result.stdout or "") if shell_ok(path_result) else []
        installed = bool(apk_paths)
        readable = None
        root = None
        version = None
        access_error = ""
        if installed:
            for candidate in remote_roots(package):
                probe = adb.shell(f"ls -d {sh_quote(candidate)}", timeout=20)
                if shell_ok(probe) and candidate in (probe.stdout or ""):
                    root = candidate
                    cat = adb.shell(f"cat {sh_quote(candidate + '/version.txt')}", timeout=20)
                    if shell_ok(cat) and (cat.stdout or "").strip():
                        version = parse_version_text(cat.stdout)
                        readable = True
                    else:
                        readable = True
                        access_error = ((cat.stderr or cat.stdout or "")).strip()[:200]
                    break
                access_error = ((probe.stderr or probe.stdout or "")).strip()[:200]
            if root is None:
                readable = False
        found.append(
            {
                "channel": name,
                "label": spec.get("label") or name,
                "package": package,
                "installed": installed,
                "apk_paths": apk_paths,
                "apk_count": len(apk_paths),
                "split_apk": len(apk_paths) > 1,
                "data_root": root,
                "readable": readable,
                "version": version,
                "access_error": access_error,
            }
        )

    capability_layers = {
        "adb_connected": ident.get("code") == 0 or bool(ident.get("id")),
        "adb_authorized": "unauthorized" not in (ident.get("error") or "").lower(),
        "client_package_present": any(c["installed"] for c in found),
        "client_version_readable": any(bool((c.get("version") or {}).get("current_version")) for c in found),
        "external_data_readable": any(bool(c.get("readable")) for c in found),
        "shell_root_now": bool(ident.get("root")),
        "tcpdump_binary_present": bool(tcpdump_path),
        "tcpdump_path": tcpdump_path,
        "note": (
            "shell_root_now 表示当前默认 shell 是否已为 uid=0；部分模拟器需在设置中开启 Root 权限并经用户授权执行 adb root 后才能用于抓包或运行时探测。"
            "未开启 Root 不影响版本识别与客户端文件快照同步。"
        ),
    }
    return {
        "device": adb.serial,
        "identity": ident,
        "capability_layers": capability_layers,
        "clients": found,
    }


def _parse_md5_lines(text: str, root: str = "") -> dict[str, str]:
    found = {}
    root_norm = root.replace("\\", "/").rstrip("/")
    for line in text.splitlines():
        line = line.strip()
        if len(line) < 34:
            continue
        digest = line[:32].lower()
        if not re.fullmatch(r"[0-9a-f]{32}", digest):
            continue
        rel = line[32:].strip().lstrip("*").strip().replace("\\", "/")
        if rel.startswith("./"):
            rel = rel[2:]
        if root_norm and rel.startswith(root_norm + "/"):
            rel = rel[len(root_norm) + 1 :]
        rel = _safe_rel(rel)
        if rel:
            found[rel] = digest
    return found


def parse_size_list(text: str, root: str = "") -> dict[str, int]:
    found = {}
    root_norm = root.replace("\\", "/").rstrip("/")
    for line in text.splitlines():
        if "|" not in line:
            continue
        size_text, path = line.split("|", 1)
        size_text = size_text.strip()
        if not size_text.isdigit():
            continue
        rel = path.strip().replace("\\", "/")
        if rel.startswith("./"):
            rel = rel[2:]
        if root_norm and rel.startswith(root_norm + "/"):
            rel = rel[len(root_norm) + 1 :]
        rel = _safe_rel(rel)
        if rel:
            found[rel] = int(size_text)
    return found


def listing_errors(text: str) -> list[str]:
    rows = []
    for line in (text or "").splitlines():
        lowered = line.lower()
        if "permission denied" in lowered or "not permitted" in lowered:
            rows.append(line.strip()[:240])
    return rows


def remote_sizes(adb: Adb, root: str) -> tuple[dict[str, int], list[str], dict[str, int]]:
    script = f"cd {sh_quote(root)} && find . -type f -exec stat -c '%s|%n' {{}} +"
    result = adb.shell(script, timeout=300)
    raw_sizes = parse_size_list(result.stdout or "", root)
    errors = listing_errors((result.stderr or "") + "\n" + (result.stdout or ""))
    if not raw_sizes:
        detail = ((result.stderr or "") + (result.stdout or "")).strip()
        raise XianError(f"无法建立客户端文件清单：{detail[:300]}", code=3)
    filtered: dict[str, int] = {}
    excluded_counts: dict[str, int] = {}
    for rel, sz in raw_sizes.items():
        excl, reason = is_excluded_external_file(rel)
        if excl:
            excluded_counts[reason] = excluded_counts.get(reason, 0) + 1
            continue
        filtered[rel] = sz
    return filtered, errors, excluded_counts


def fingerprint_sizes(sizes: dict[str, int]) -> str:
    digest = hashlib.sha256()
    for rel in sorted(sizes):
        digest.update(rel.encode())
        digest.update(str(sizes[rel]).encode())
    return digest.hexdigest()


def load_journal(path: Path) -> dict[str, dict]:
    found = {}
    if not path.is_file():
        return found
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("rel"):
            found[item["rel"]] = item
    return found


def append_journal(path: Path, item: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")


def remote_manifest(adb: Adb, root: str, only: list[str] | None = None) -> dict[str, str]:
    if only:
        found = {}
        for raw_rel in only:
            rel = _safe_rel(raw_rel)
            if not rel:
                raise XianError(f"非法相对路径：{raw_rel}", code=1)
            result = adb.shell(f"md5sum {sh_quote(root.rstrip('/') + '/' + rel)}", timeout=40)
            found.update(_parse_md5_lines(result.stdout or "", root))
        return found
    script = (
        f"cd {sh_quote(root)} && "
        "(command -v md5sum >/dev/null 2>&1 && find . -type f -exec md5sum {} +) || "
        "(command -v toybox >/dev/null 2>&1 && toybox find . -type f | while IFS= read -r f; do toybox md5sum \"$f\"; done)"
    )
    result = adb.shell(script, timeout=1800)
    parsed = _parse_md5_lines(result.stdout or "", root)
    if parsed:
        return {k: v for k, v in parsed.items() if not is_excluded_external_file(k)[0]}
    listing = adb.shell(f"cd {sh_quote(root)} && find . -type f", timeout=180)
    if not shell_ok(listing):
        detail = ((listing.stderr or "") + (listing.stdout or "")).strip()
        raise XianError(f"无法读取客户端文件清单：{detail[:300]}", code=3)
    raise XianError(
        "设备上没有可用的 md5sum，已停止同步，避免把只看文件名的结果当成内容校验。",
        code=2,
        payload={"files_seen": len([ln for ln in (listing.stdout or "").splitlines() if ln.strip()])},
    )


def _known_files(warehouse: Warehouse, channel: str) -> dict[str, dict]:
    found = {}
    for snap in warehouse.list_snapshots(channel):
        data = warehouse.read_snapshot(channel, snap["id"])
        for item in data.get("files") or []:
            found[item["rel"]] = item
    return found


def _store_local(warehouse: Warehouse, local: Path, origin: str = "hotfix") -> dict:
    meta = warehouse.put_file_with_meta(local)
    return {
        "sha256": meta["sha256"],
        "size": meta["size"],
        "md5": meta["md5"],
        "reused": False,
        "origin": origin,
    }


def _extract_apk_assets_into_warehouse(
    warehouse: Warehouse,
    apk_file: Path,
    hotfix_map: dict[str, dict],
    *,
    apk_label: str = "",
    apk_md5: str = "",
) -> dict:
    """Stream non-overridden `assets/*` entries from a local APK zip into Warehouse blobs."""
    apk_file = Path(apk_file)
    label = apk_label or apk_file.name
    cache_key = apk_md5 or md5_file(apk_file)
    cache_file = warehouse.root / "cache" / "apk_index" / f"{cache_key}.json"

    cached_entries: dict[str, dict] = {}
    cached_all_rels: list[str] | None = None
    if cache_file.is_file():
        try:
            loaded = json.loads(cache_file.read_text(encoding="utf-8"))
            cached_entries = loaded.get("entries") or {}
            cached_all_rels = loaded.get("all_rels")
        except Exception:
            cached_entries = {}
            cached_all_rels = None

    # Fast path: if APK index cache is complete and every needed non-hotfix blob already exists in warehouse
    if cached_all_rels is not None:
        can_reuse_all = True
        for rel in cached_all_rels:
            if rel in hotfix_map:
                continue
            item = cached_entries.get(rel)
            if not item or not warehouse.has_blob(item.get("sha256") or ""):
                can_reuse_all = False
                break
        if can_reuse_all:
            added: dict[str, dict] = {}
            overridden = 0
            for rel in cached_all_rels:
                if rel in hotfix_map:
                    hotfix_map[rel]["overrode_apk"] = True
                    overridden += 1
                else:
                    entry = cached_entries[rel]
                    added[rel] = {
                        "rel": rel,
                        "sha256": entry["sha256"],
                        "size": entry["size"],
                        "md5": entry["md5"],
                        "reused": True,
                        "origin": "apk_base",
                        "apk_source": label,
                    }
            return {
                "ok": True,
                "apk_source": label,
                "apk_md5": cache_key,
                "total_asset_entries": len(cached_all_rels),
                "added_entries": added,
                "overridden_by_hotfix": overridden,
                "reused_from_apk_cache": True,
                "version_text": (cached_entries.get("__apk_meta_version_txt__") or {}).get("text", ""),
                "errors": [],
            }

    added_entries: dict[str, dict] = {}
    overridden = 0
    all_rels: list[str] = []
    errors: list[dict] = []
    version_text = ""

    try:
        with zipfile.ZipFile(apk_file, "r") as zf:
            for info in zf.infolist():
                rel = normalize_apk_asset_rel(info.filename)
                if not rel:
                    continue
                all_rels.append(rel)
                if rel == "version.txt":
                    try:
                        version_text = zf.read(info).decode("utf-8", errors="replace")
                    except Exception:
                        version_text = ""
                if rel in hotfix_map:
                    hotfix_map[rel]["overrode_apk"] = True
                    overridden += 1
                    continue
                prev = cached_entries.get(rel)
                if (
                    prev
                    and prev.get("size") == info.file_size
                    and warehouse.has_blob(prev.get("sha256") or "")
                ):
                    added_entries[rel] = {
                        "rel": rel,
                        "sha256": prev["sha256"],
                        "size": prev["size"],
                        "md5": prev["md5"],
                        "reused": True,
                        "origin": "apk_base",
                        "apk_source": label,
                    }
                    continue
                try:
                    with zf.open(info, "r") as stream:
                        meta = warehouse.put_stream(stream)
                    entry_record = {
                        "sha256": meta["sha256"],
                        "size": meta["size"],
                        "md5": meta["md5"],
                    }
                    cached_entries[rel] = entry_record
                    added_entries[rel] = {
                        "rel": rel,
                        **entry_record,
                        "reused": bool(meta.get("blob_reused")),
                        "origin": "apk_base",
                        "apk_source": label,
                    }
                except Exception as exc:
                    errors.append({"rel": rel, "apk": label, "error": f"{type(exc).__name__}: {exc}"})
    except (zipfile.BadZipFile, OSError) as exc:
        return {
            "ok": False,
            "apk_source": label,
            "apk_md5": cache_key,
            "total_asset_entries": 0,
            "added_entries": {},
            "overridden_by_hotfix": 0,
            "reused_from_apk_cache": False,
            "version_text": "",
            "errors": [{"apk": label, "error": f"APK 读取失败: {type(exc).__name__}: {exc}"}],
        }

    if not errors:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            if version_text:
                cached_entries["__apk_meta_version_txt__"] = {"text": version_text}
            cache_file.write_text(
                json.dumps({"apk_md5": cache_key, "all_rels": all_rels, "entries": cached_entries}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    return {
        "ok": len(errors) == 0,
        "apk_source": label,
        "apk_md5": cache_key,
        "total_asset_entries": len(all_rels),
        "added_entries": added_entries,
        "overridden_by_hotfix": overridden,
        "reused_from_apk_cache": False,
        "version_text": version_text,
        "errors": errors,
    }


def _remote_apk_md5s(adb: Adb, apk_paths: list[str]) -> dict[str, str]:
    if not apk_paths:
        return {}
    quoted = " ".join(sh_quote(p) for p in apk_paths)
    cmd = f"(command -v md5sum >/dev/null 2>&1 && md5sum {quoted}) || (command -v toybox >/dev/null 2>&1 && toybox md5sum {quoted})"
    res = adb.shell(cmd, timeout=180)
    found: dict[str, str] = {}
    for line in (res.stdout or "").splitlines():
        line = line.strip()
        if len(line) < 34:
            continue
        digest = line[:32].lower()
        if not re.fullmatch(r"[0-9a-f]{32}", digest):
            continue
        p = line[32:].strip().lstrip("*").strip()
        if p:
            found[p] = digest
    return found


def _sync_device_apks(
    adb: Adb,
    warehouse: Warehouse,
    channel: str,
    apk_paths: list[str],
    hotfix_map: dict[str, dict],
) -> dict:
    """Read-only merge of device APK (`base.apk` + Split APKs) `assets/` into Warehouse."""
    if not apk_paths:
        return {
            "ok": False,
            "apk_count": 0,
            "merged_files": {},
            "overridden_by_hotfix": 0,
            "pulled": 0,
            "reused": 0,
            "version_text": "",
            "errors": [{"apk": "(none)", "error": "pm path 未返回任何可读 APK 路径"}],
        }

    remote_md5_map = _remote_apk_md5s(adb, apk_paths)
    merged_apk_files: dict[str, dict] = {}
    total_overridden = 0
    pulled = 0
    reused = 0
    all_errors: list[dict] = []
    apk_version_text = ""

    staging_dir = warehouse.root / "cache" / "pull" / "apk" / channel
    staging_dir.mkdir(parents=True, exist_ok=True)

    for idx, remote_apk in enumerate(apk_paths):
        apk_name = Path(remote_apk.replace("\\", "/")).name or f"split_{idx}.apk"
        known_md5 = remote_md5_map.get(remote_apk, "")
        # Try zero-pull fast path if APK MD5 is already indexed and all needed blobs exist
        if known_md5:
            cache_file = warehouse.root / "cache" / "apk_index" / f"{known_md5}.json"
            if cache_file.is_file():
                res = _extract_apk_assets_into_warehouse(
                    warehouse,
                    staging_dir / apk_name,
                    hotfix_map,
                    apk_label=remote_apk,
                    apk_md5=known_md5,
                )
                if res.get("reused_from_apk_cache"):
                    for rel, item in res["added_entries"].items():
                        merged_apk_files[rel] = item
                        reused += 1
                    total_overridden += res["overridden_by_hotfix"]
                    if res.get("version_text") and not apk_version_text:
                        apk_version_text = res["version_text"]
                    continue

        local_apk = staging_dir / f"{idx:02d}_{apk_name}"
        try:
            adb.pull(remote_apk, local_apk, timeout=900)
            res = _extract_apk_assets_into_warehouse(
                warehouse,
                local_apk,
                hotfix_map,
                apk_label=remote_apk,
                apk_md5=known_md5,
            )
            if not res["ok"]:
                all_errors.extend(res["errors"])
            for rel, item in res["added_entries"].items():
                merged_apk_files[rel] = item
                if item.get("reused"):
                    reused += 1
                else:
                    pulled += 1
            total_overridden += res["overridden_by_hotfix"]
            if res.get("version_text") and not apk_version_text:
                apk_version_text = res["version_text"]
        except XianError as exc:
            all_errors.append({"apk": remote_apk, "error": str(exc)})
        finally:
            local_apk.unlink(missing_ok=True)

    return {
        "ok": len(all_errors) == 0,
        "apk_count": len(apk_paths),
        "apk_paths": apk_paths,
        "merged_files": merged_apk_files,
        "overridden_by_hotfix": total_overridden,
        "pulled": pulled,
        "reused": reused,
        "version_text": apk_version_text,
        "errors": all_errors,
    }


def _pull_single_from_apk(adb: Adb, warehouse: Warehouse, apk_paths: list[str], rel: str) -> dict | None:
    """Read-only extraction of a single `assets/<rel>` entry from remote APK(s) for `--include`."""
    entry = f"assets/{rel}"
    for remote_apk in reversed(apk_paths):
        res = adb.exec_out(["unzip", "-p", remote_apk, entry], timeout=120)
        raw = res.stdout or b""
        if res.returncode == 0 and raw:
            meta = warehouse.put_stream(io.BytesIO(raw))
            return {
                "rel": rel,
                "sha256": meta["sha256"],
                "size": meta["size"],
                "md5": meta["md5"],
                "reused": bool(meta.get("blob_reused")),
                "origin": "apk_base",
                "apk_source": remote_apk,
            }
    return None


def inspect_snapshot_completeness(manifest: dict) -> dict:
    """Evaluate snapshot completeness, dual-source coverage, and category distribution."""
    files = manifest.get("files") or []
    origins: dict[str, int] = {}
    categories: dict[str, int] = {}
    overrode_apk_count = 0

    for item in files:
        orig = item.get("origin") or "unknown"
        origins[orig] = origins.get(orig, 0) + 1
        if item.get("overrode_apk"):
            overrode_apk_count += 1
        rel = str(item.get("rel") or "")
        top = rel.split("/", 1)[0] if "/" in rel else "(root)"
        categories[top] = categories.get(top, 0) + 1

    src_sum = manifest.get("source_summary") or {}
    has_apk = bool(origins.get("apk_base") or src_sum.get("has_apk_base") or overrode_apk_count > 0)
    has_hotfix = bool(origins.get("hotfix") or src_sum.get("has_hotfix"))
    unreadable = manifest.get("unreadable") or []
    list_errs = manifest.get("listing_errors") or []
    missing_sources = manifest.get("missing_sources") or []

    warnings: list[str] = []
    if not manifest.get("complete") or manifest.get("incomplete"):
        warnings.append("快照标记为 incomplete（不完整），不能作为全量基线或跨版本删除判据。")
    if missing_sources:
        warnings.append(f"缺失数据源：{', '.join(missing_sources)}。")
    if unreadable:
        warnings.append(f"存在 {len(unreadable)} 个未读取或校验失败条目。")
    if list_errs:
        warnings.append(f"目录扫描存在 {len(list_errs)} 条权限受限错误。")
    if origins.get("directory") and not has_apk and categories.get("Lua64", 0) > 0 and categories.get("Lua64", 0) < 500:
        warnings.append(
            f"单目录导入仅含 {categories.get('Lua64', 0)} 个 Lua64 包，疑似仅导入了外部热更目录而缺少 APK 底包（会导致仙友/道宝等未热更表缺失）。"
        )

    return {
        "complete": bool(manifest.get("complete") is True and not manifest.get("incomplete")),
        "dual_source_verified": bool(has_apk and has_hotfix),
        "has_apk_base": has_apk,
        "has_hotfix": has_hotfix,
        "overrode_apk_count": overrode_apk_count,
        "origins": origins,
        "categories": categories,
        "missing_sources": missing_sources,
        "unreadable_count": len(unreadable),
        "listing_error_count": len(list_errs),
        "warnings": warnings,
    }


def sync_device(
    adb: Adb,
    warehouse: Warehouse,
    channel: str,
    package: str,
    yes: bool = False,
    include: list[str] | None = None,
) -> dict:
    if not yes:
        raise NeedConfirm(
            "这会把模拟器里的游戏客户端文件（含安装包底包 assets 与外部热更目录）只读复制到本地数据仓库。"
            "检查环境或读取版本不算同意。已有快照不会被覆盖。确认复制范围后再加 --yes。",
            payload={"channel": channel, "package": package},
        )
    info = discover_client(adb, {channel: {"package": package, "label": channel}})
    client = info["clients"][0]
    if not client["installed"]:
        raise XianError(f"设备上没有安装 {package}", code=2)

    warehouse.ensure()
    root = client.get("data_root")
    apk_paths = client.get("apk_paths") or []

    if include:
        return _sync_selected(adb, warehouse, channel, client, root, apk_paths, include)
    return _sync_full(adb, warehouse, channel, client, root, apk_paths)


def _sync_selected(
    adb: Adb,
    warehouse: Warehouse,
    channel: str,
    client: dict,
    root: str | None,
    apk_paths: list[str],
    include: list[str],
) -> dict:
    normalized_include: list[str] = []
    for raw_rel in include:
        rel = _safe_rel(raw_rel)
        if not rel:
            raise XianError(f"非法相对路径：{raw_rel}", code=1)
        normalized_include.append(rel)

    remote = remote_manifest(adb, root, only=normalized_include) if root else {}
    known = _known_files(warehouse, channel)
    files, pulled, reused, failures = [], 0, 0, []
    staging = warehouse.root / "cache" / "pull" / "selected"

    for rel in normalized_include:
        digest = remote.get(rel)
        if digest and root:
            prev = known.get(rel)
            if prev and prev.get("md5") == digest and warehouse.has_blob(prev.get("sha256") or ""):
                files.append({**prev, "rel": rel, "md5": digest, "reused": True, "origin": "hotfix"})
                reused += 1
                continue
            local = staging / rel
            try:
                adb.pull(f"{root}/{rel}", local, allow_empty=True)
                item = _store_local(warehouse, local, origin="hotfix")
                if item["md5"] != digest:
                    failures.append({"rel": rel, "error": "md5 mismatch", "remote": digest, "local": item["md5"]})
                    continue
                files.append({"rel": rel, **item})
                pulled += 1
                local.unlink(missing_ok=True)
                continue
            except XianError as exc:
                failures.append({"rel": rel, "source": "hotfix", "error": str(exc)})
                continue

        # Fallback to APK `assets/<rel>` if not present in external hotfix dir
        if apk_paths:
            apk_item = _pull_single_from_apk(adb, warehouse, apk_paths, rel)
            if apk_item is not None:
                files.append(apk_item)
                if apk_item.get("reused"):
                    reused += 1
                else:
                    pulled += 1
                continue

        failures.append({"rel": rel, "error": "既未在外部热更目录找到，也未在 APK assets/ 中找到"})

    if not files:
        raise XianError("没有成功提取任何指定文件。", code=3, payload={"include": normalized_include, "failures": failures})

    return _commit_sync(
        warehouse,
        channel,
        client,
        adb,
        root,
        files,
        failures,
        pulled,
        reused,
        full=False,
        listing_errors=[],
        sizes=None,
        missing_sources=[],
        impact_scope=["当前为 --include 局部提取快照，仅包含显式指定的相对路径，不能当作完整快照。"],
        source_summary={
            "mode": "selected_include",
            "has_apk_base": any(f.get("origin") == "apk_base" for f in files),
            "has_hotfix": any(f.get("origin") == "hotfix" for f in files),
            "apk_paths": apk_paths,
        },
    )


def _sync_full(
    adb: Adb,
    warehouse: Warehouse,
    channel: str,
    client: dict,
    root: str | None,
    apk_paths: list[str],
) -> dict:
    missing_sources: list[str] = []
    impact_scope: list[str] = []
    denied: list[str] = []
    failures: list[dict] = []
    hotfix_map: dict[str, dict] = {}
    pulled = 0
    reused = 0
    sizes: dict[str, int] | None = None
    excluded_external: dict[str, int] = {}

    # Step 1: Sync external hotfix directory (`files/`) if readable
    if not root:
        missing_sources.append("hotfix_external_files")
        impact_scope.append(
            f"外部热更目录不可读或尚未生成（{client.get('access_error') or 'Android Scoped Storage 权限受限或游戏尚未启动热更'}），"
            "缺少安装底包之后的所有热更新脚本、新增配置表与热更资源。"
        )
    else:
        try:
            sizes, denied, excluded_external = remote_sizes(adb, root)
            if denied:
                missing_sources.append("hotfix_partial_permission_denied")
                impact_scope.append(f"外部热更目录存在 {len(denied)} 处权限拒绝，部分热更文件无法读取。")
            token = fingerprint_sizes(sizes)
            journal_path = warehouse.root / "cache" / "sync" / channel / token[:16] / "journal.jsonl"
            journal = load_journal(journal_path)
            known = _known_files(warehouse, channel)
            baseline = latest_complete(warehouse, channel)
            remote_md5 = {}
            if baseline or known:
                try:
                    remote_md5 = remote_manifest(adb, root)
                except XianError:
                    remote_md5 = {}
            tree = warehouse.root / "cache" / "sync" / channel / token[:16] / "tree"
            missing_local = [
                rel
                for rel, size in sizes.items()
                if not _journal_hit(journal, known, rel, size, remote_md5.get(rel), warehouse)
                and (not (tree / rel).is_file() or (tree / rel).stat().st_size != size)
            ]
            if missing_local and not tree.exists():
                adb.pull_tree(root, tree, timeout=7200)
            for rel, size in sorted(sizes.items()):
                hit = _journal_hit(journal, known, rel, size, remote_md5.get(rel), warehouse)
                if hit:
                    hit_rec = {**hit, "origin": "hotfix"}
                    hotfix_map[rel] = hit_rec
                    reused += 1
                    continue
                local = tree / rel
                try:
                    if not local.is_file() or local.stat().st_size != size:
                        adb.pull(f"{root}/{rel}", local, allow_empty=(size == 0))
                    if not local.is_file() or local.stat().st_size != size:
                        failures.append(
                            {
                                "rel": rel,
                                "source": "hotfix",
                                "error": "size mismatch",
                                "remote_size": size,
                                "local_size": local.stat().st_size if local.is_file() else None,
                            }
                        )
                        continue
                    item = _store_local(warehouse, local, origin="hotfix")
                    if remote_md5.get(rel) and item["md5"] != remote_md5[rel]:
                        failures.append(
                            {"rel": rel, "source": "hotfix", "error": "md5 mismatch", "remote": remote_md5[rel], "local": item["md5"]}
                        )
                        continue
                    record = {"rel": rel, **item}
                    append_journal(journal_path, record)
                    journal[rel] = record
                    hotfix_map[rel] = record
                    pulled += 1
                except XianError as exc:
                    failures.append({"rel": rel, "source": "hotfix", "error": str(exc)})
        except XianError as exc:
            missing_sources.append("hotfix_external_files")
            failures.append({"source": "hotfix", "error": str(exc)})
            impact_scope.append(f"外部热更目录读取失败（{exc}），缺少热更覆盖资源。")

    # Step 2: Merge APK base `assets/` (`base.apk` + Split APKs), with `hotfix_map` taking priority
    apk_res = _sync_device_apks(adb, warehouse, channel, apk_paths, hotfix_map)
    if not apk_res["ok"]:
        missing_sources.append("apk_base_assets")
        failures.extend(apk_res["errors"])
        impact_scope.append(
            "APK 安装包底包 assets/ 未能完整读取，可能缺失约 760+ 个未热更底包 Lua 脚本（如仙友、道宝、曲线表）及数千个基础美术/音频包。"
        )
    pulled += apk_res["pulled"]
    reused += apk_res["reused"]

    # Fallback version from APK assets/version.txt if external version.txt was unavailable
    if not (client.get("version") or {}).get("current") and apk_res.get("version_text"):
        client = dict(client)
        client["version"] = parse_version_text(apk_res["version_text"])

    merged_files_map: dict[str, dict] = {}
    merged_files_map.update(apk_res["merged_files"])
    merged_files_map.update(hotfix_map)  # Hotfix strictly overrides APK base!
    merged_files = [merged_files_map[k] for k in sorted(merged_files_map)]

    if not merged_files:
        raise XianError(
            f"{client['package']} 的外部热更目录与 APK 底包均无法读取，同步失败。",
            code=2,
            payload={"client": client, "failures": failures},
        )

    source_summary = {
        "mode": "dual_source_adb",
        "has_apk_base": bool(apk_res["ok"] and (apk_res["merged_files"] or apk_res["overridden_by_hotfix"] > 0)),
        "has_hotfix": bool(root and not ("hotfix_external_files" in missing_sources)),
        "apk_count": len(apk_paths),
        "apk_paths": apk_paths,
        "apk_only_files": len(apk_res["merged_files"]),
        "hotfix_files": len(hotfix_map),
        "overridden_apk_files": apk_res["overridden_by_hotfix"],
        "excluded_external_files": excluded_external,
        "total_merged_files": len(merged_files),
    }

    return _commit_sync(
        warehouse,
        channel,
        client,
        adb,
        root,
        merged_files,
        failures,
        pulled,
        reused,
        full=True,
        listing_errors=denied,
        sizes=sizes,
        missing_sources=missing_sources,
        impact_scope=impact_scope,
        source_summary=source_summary,
    )


def _journal_hit(journal, known, rel, size, remote_digest, warehouse):
    in_journal = rel in journal
    prev = journal.get(rel) if in_journal else known.get(rel)
    if not prev or prev.get("size") != size or not warehouse.has_blob(prev.get("sha256") or ""):
        return None
    if not in_journal:
        if not remote_digest or not prev.get("md5") or prev["md5"] != remote_digest:
            return None
    elif remote_digest and prev.get("md5") and prev["md5"] != remote_digest:
        return None
    return {"rel": rel, "sha256": prev["sha256"], "size": size, "md5": prev.get("md5") or remote_digest, "reused": True}


def _commit_sync(
    warehouse: Warehouse,
    channel: str,
    client: dict,
    adb: Adb,
    root: str | None,
    files: list[dict],
    failures: list[dict],
    pulled: int,
    reused: int,
    full: bool,
    listing_errors: list[str],
    sizes: dict[str, int] | None,
    missing_sources: list[str] | None = None,
    impact_scope: list[str] | None = None,
    source_summary: dict | None = None,
) -> dict:
    missing_sources = list(missing_sources or [])
    impact_scope = list(impact_scope or [])
    complete = bool(full) and not failures and not listing_errors and not missing_sources
    if sizes is not None:
        hotfix_count = sum(1 for f in files if f.get("origin") == "hotfix")
        if hotfix_count != len(sizes):
            complete = False

    baseline = latest_complete(warehouse, channel)
    version = (client.get("version") or {}).get("current") or "unknown"
    stamp = utc_stamp()
    safe_version = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in version)
    snap_id = f"{safe_version}__{stamp}"
    manifest = {
        "version": version,
        "collected_at": stamp,
        "source": {
            "kind": "adb",
            "device": adb.serial,
            "package": client["package"],
            "data_root": root,
            "apk_paths": client.get("apk_paths") or [],
        },
        "source_summary": source_summary or {},
        "version_history_tail": (client.get("version") or {}).get("history_tail") or [],
        "files": files,
        "complete": complete,
        "incomplete": not complete,
        "scope": ["*"] if full else sorted({item["rel"] for item in files}),
        "missing_sources": missing_sources,
        "impact_scope": impact_scope,
        "unreadable": failures,
        "listing_errors": listing_errors,
    }
    warehouse.commit_snapshot(channel, snap_id, manifest)
    completeness = inspect_snapshot_completeness(manifest)
    if complete and baseline:
        diff = diff_manifests(baseline, manifest)
    elif complete:
        diff = None
    else:
        diff = {
            "partial": True,
            "note": "这不是完整版本，不能当作整包对比基线。",
            "failed": len(failures),
            "missing_sources": missing_sources,
            "impact_scope": impact_scope,
        }
    payload = {
        "id": snap_id,
        "channel": channel,
        "version": version,
        "files": len(files),
        "pulled": pulled,
        "reused": reused,
        "failed": len(failures),
        "complete": complete,
        "incomplete": not complete,
        "source_summary": source_summary or {},
        "completeness": completeness,
        "missing_sources": missing_sources,
        "impact_scope": impact_scope,
        "diff_from_previous": diff,
    }
    if not complete and full:
        impact_msg = "；".join(impact_scope) if impact_scope else "部分文件未通过校验或无法读取"
        raise XianError(
            f"快照已按 incomplete（不完整）状态保存，严禁当作完整同步成功：{impact_msg}。历史完整快照未被覆盖。",
            code=3,
            payload=payload,
        )
    if not complete and not full and failures:
        raise XianError(
            "局部提取快照已保存，但部分请求文件未能读取。",
            code=3,
            payload=payload,
        )
    return payload


def _resolve_apk_inputs(apk: Path | None) -> list[Path]:
    if apk is None:
        return []
    apk = Path(apk)
    if apk.is_file():
        return [apk]
    if apk.is_dir():
        found = sorted(p for p in apk.glob("*.apk") if p.is_file())
        found.sort(key=lambda p: (0 if p.name.lower() == "base.apk" else 1, p.name.lower()))
        if not found:
            raise XianError(f"指定的 APK 目录中未找到任何 .apk 文件：{apk}")
        return found
    raise XianError(f"指定的 APK 路径不存在：{apk}")


def import_directory(
    warehouse: Warehouse,
    channel: str,
    version: str,
    src: Path,
    apk: Path | None = None,
) -> dict:
    """Import local client files into Warehouse, supporting APK base + hotfix dual-source merge."""
    src = Path(src)
    if not src.exists():
        raise XianError(f"输入路径不存在：{src}")

    apk_files = _resolve_apk_inputs(apk)
    hotfix_dir: Path | None = None

    if src.is_file():
        if src.suffix.lower() != ".apk":
            raise XianError(f"输入路径不是目录或 .apk 文件：{src}")
        if src not in apk_files:
            apk_files.insert(0, src)
    elif src.is_dir():
        # Auto-detect layout where parent directory holds both `files/` hotfix tree and `*.apk` base package(s)
        nested_files = src / "files"
        sibling_apks = sorted(p for p in src.glob("*.apk") if p.is_file())
        if not apk_files and nested_files.is_dir() and sibling_apks:
            hotfix_dir = nested_files
            apk_files = sibling_apks
            apk_files.sort(key=lambda p: (0 if p.name.lower() == "base.apk" else 1, p.name.lower()))
        else:
            hotfix_dir = src

    # Backward-compatible fast path for plain single-directory imports without APKs
    if hotfix_dir is not None and not apk_files:
        warehouse.ensure()
        files = []
        excluded_counts: dict[str, int] = {}
        detected_version = ""
        ver_file = hotfix_dir / "version.txt"
        if ver_file.is_file():
            detected_version = parse_version_text(ver_file.read_text(encoding="utf-8", errors="replace")).get("current") or ""
        final_version = detected_version if (not version or version == "auto") and detected_version else (version or "unknown")

        for path in sorted(p for p in hotfix_dir.rglob("*") if p.is_file()):
            rel = path.relative_to(hotfix_dir).as_posix()
            excl, reason = is_excluded_external_file(rel)
            if excl:
                excluded_counts[reason] = excluded_counts.get(reason, 0) + 1
                continue
            meta = warehouse.put_file_with_meta(path)
            files.append(
                {
                    "rel": rel,
                    "sha256": meta["sha256"],
                    "size": meta["size"],
                    "md5": meta["md5"],
                    "origin": "directory",
                }
            )
        stamp = utc_stamp()
        safe_version = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in final_version)
        snap_id = f"{safe_version}__{stamp}"
        source_summary = {
            "mode": "single_directory",
            "has_apk_base": False,
            "has_hotfix": True,
            "excluded_external_files": excluded_counts,
            "total_merged_files": len(files),
        }
        manifest = {
            "version": final_version,
            "collected_at": stamp,
            "source": {"kind": "directory", "path": str(hotfix_dir)},
            "source_summary": source_summary,
            "files": files,
            "incomplete": False,
            "complete": True,
            "scope": ["*"],
        }
        warehouse.commit_snapshot(channel, snap_id, manifest)
        return {
            "id": snap_id,
            "version": final_version,
            "files": len(files),
            "channel": channel,
            "complete": True,
            "source_summary": source_summary,
            "completeness": inspect_snapshot_completeness(manifest),
        }

    # Dual-source (APK + hotfix) or APK-only import
    warehouse.ensure()
    hotfix_map: dict[str, dict] = {}
    excluded_counts = {}
    detected_version = ""

    if hotfix_dir is not None:
        ver_file = hotfix_dir / "version.txt"
        if ver_file.is_file():
            detected_version = parse_version_text(ver_file.read_text(encoding="utf-8", errors="replace")).get("current") or ""
        for path in sorted(p for p in hotfix_dir.rglob("*") if p.is_file()):
            rel = path.relative_to(hotfix_dir).as_posix()
            excl, reason = is_excluded_external_file(rel)
            if excl:
                excluded_counts[reason] = excluded_counts.get(reason, 0) + 1
                continue
            meta = warehouse.put_file_with_meta(path)
            hotfix_map[rel] = {
                "rel": rel,
                "sha256": meta["sha256"],
                "size": meta["size"],
                "md5": meta["md5"],
                "reused": bool(meta.get("blob_reused")),
                "origin": "hotfix",
            }

    apk_merged: dict[str, dict] = {}
    overridden_total = 0
    apk_errors: list[dict] = []
    apk_version_text = ""

    for apk_path in apk_files:
        res = _extract_apk_assets_into_warehouse(warehouse, apk_path, hotfix_map, apk_label=apk_path.name)
        if not res["ok"]:
            apk_errors.extend(res["errors"])
        apk_merged.update(res["added_entries"])
        overridden_total += res["overridden_by_hotfix"]
        if res.get("version_text") and not apk_version_text:
            apk_version_text = res["version_text"]

    if not detected_version and apk_version_text:
        detected_version = parse_version_text(apk_version_text).get("current") or ""
    final_version = detected_version if (not version or version == "auto") and detected_version else (version or "unknown")

    merged_map: dict[str, dict] = {}
    merged_map.update(apk_merged)
    merged_map.update(hotfix_map)
    merged_files = [merged_map[k] for k in sorted(merged_map)]

    has_hotfix = hotfix_dir is not None
    missing_sources: list[str] = []
    impact_scope: list[str] = []
    if not has_hotfix:
        missing_sources.append("hotfix_external_files")
        impact_scope.append("当前仅导入了 APK 底包，未提供外部热更目录 files/，缺少热更新后的配置与资源。")
    if apk_errors:
        missing_sources.append("apk_base_assets")
        impact_scope.append("部分 APK 分包损坏或读取失败，底包资源不完整。")

    complete = bool(has_hotfix and not apk_errors)
    stamp = utc_stamp()
    safe_version = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in final_version)
    snap_id = f"{safe_version}__{stamp}"
    source_summary = {
        "mode": "dual_source_local" if has_hotfix else "apk_only_local",
        "has_apk_base": len(apk_errors) == 0 and bool(apk_files),
        "has_hotfix": has_hotfix,
        "apk_count": len(apk_files),
        "apk_files": [p.name for p in apk_files],
        "apk_only_files": len(apk_merged),
        "hotfix_files": len(hotfix_map),
        "overridden_apk_files": overridden_total,
        "excluded_external_files": excluded_counts,
        "total_merged_files": len(merged_files),
    }
    manifest = {
        "version": final_version,
        "collected_at": stamp,
        "source": {
            "kind": "dual_directory_apk" if has_hotfix else "apk",
            "hotfix_dir": str(hotfix_dir) if hotfix_dir else None,
            "apk_files": [str(p) for p in apk_files],
        },
        "source_summary": source_summary,
        "files": merged_files,
        "complete": complete,
        "incomplete": not complete,
        "scope": ["*"],
        "missing_sources": missing_sources,
        "impact_scope": impact_scope,
        "unreadable": apk_errors,
        "listing_errors": [],
    }
    warehouse.commit_snapshot(channel, snap_id, manifest)
    payload = {
        "id": snap_id,
        "version": final_version,
        "files": len(merged_files),
        "channel": channel,
        "complete": complete,
        "incomplete": not complete,
        "source_summary": source_summary,
        "completeness": inspect_snapshot_completeness(manifest),
        "missing_sources": missing_sources,
        "impact_scope": impact_scope,
    }
    if apk_errors:
        raise XianError("本地 APK 合并导入存在读取错误，快照已标记为 incomplete。", code=3, payload=payload)
    return payload


def file_fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
