"""Decompile LuaJIT bytecode with multi-factor cache invalidation, retries, and concurrency."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from xian_skills.errors import EnvError, XianError

DECOMPILE_PIPELINE_VERSION = "2.0"
_RC_DLL_INIT_FAILED = -1073741502
_MAX_RETRY = 3

_DEC_FP_CACHE: dict[tuple[str, int, int], str] = {}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def decompiler_fingerprint(decompiler: Path | None) -> str:
    if not decompiler or not Path(decompiler).is_file():
        return "missing"
    p = Path(decompiler).resolve()
    st = p.stat()
    key = (str(p), st.st_mtime_ns, st.st_size)
    cached = _DEC_FP_CACHE.get(key)
    if cached:
        return cached
    fp = _sha256_file(p)[:16]
    _DEC_FP_CACHE[key] = fp
    return fp


def compute_decompile_cache_key(bytecode_sha256: str, dec_fp: str, is_lj: bool = True) -> str:
    tool_part = dec_fp if is_lj else "plaintext"
    raw = f"{bytecode_sha256}|{tool_part}|{DECOMPILE_PIPELINE_VERSION}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _run_decompiler(
    src: Path,
    dest: Path,
    decompiler: Path,
    work_dir: Path,
    file_token: str,
    timeout: int = 120,
) -> dict:
    with src.open("rb") as handle:
        magic = handle.read(3)
    if magic != b"\x1bLJ":
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return {"ok": True, "note": "plaintext_copied", "src": str(src), "dst": str(dest), "size": dest.stat().st_size}

    if not decompiler or not Path(decompiler).is_file():
        raise EnvError("未配置可用的 LuaJIT 反编译器。配置 decompiler_path 后再运行。仓库不附带反编译器。")

    tmp = work_dir / f"{file_token}.lua"
    out_dir = work_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    produced = out_dir / f"{file_token}.lua"
    produced.unlink(missing_ok=True)
    shutil.copyfile(src, tmp)

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    record: dict = {"src": str(src), "dst": str(dest), "ok": False, "retries": 0}
    result = None
    try:
        for attempt in range(_MAX_RETRY):
            try:
                result = subprocess.run(
                    [str(decompiler), str(tmp), "-o", str(out_dir)],
                    capture_output=True,
                    timeout=timeout,
                    creationflags=flags,
                )
            except subprocess.TimeoutExpired:
                record["err"] = f"timeout ({timeout}s)"
                return record
            if result.returncode != _RC_DLL_INIT_FAILED:
                break
            record["retries"] += 1
            time.sleep(0.5 + attempt * 0.5)

        if produced.is_file() and produced.stat().st_size > 0:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(produced), str(dest))
            record["ok"] = True
            record["size"] = dest.stat().st_size
        else:
            stdout_tail = ((result.stdout if result else b"") or b"")[-200:].decode("utf-8", "replace")
            stderr_tail = ((result.stderr if result else b"") or b"")[-200:].decode("utf-8", "replace")
            detail = (stdout_tail + " " + stderr_tail).strip()
            record["err"] = detail or f"exit={result.returncode if result else 'none'}"
    finally:
        tmp.unlink(missing_ok=True)
        produced.unlink(missing_ok=True)
    return record


def decompile_file(src: Path, dest: Path, decompiler: Path, timeout: int = 120) -> dict:
    src = Path(src)
    dest = Path(dest)
    if not src.is_file():
        raise XianError(f"没有字节码文件：{src}")
    work = Path(tempfile.mkdtemp(prefix="xian-lua-"))
    try:
        return _run_decompiler(src, dest, decompiler, work, "input", timeout=timeout)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _load_cache_manifest(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("entries"), dict):
            return loaded["entries"]
    except Exception:
        pass
    return {}


def _save_cache_manifest(path: Path, dec_fp: str, entries: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pipeline_version": DECOMPILE_PIPELINE_VERSION,
        "decompiler_fingerprint": dec_fp,
        "entries": entries,
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def decompile_tree(
    src: Path,
    dest: Path,
    decompiler: Path,
    limit: int | None = None,
    workers: int = 0,
    *,
    match_regex: str = "",
    clean_stale: bool = True,
    shared_cache_dir: Path | None = None,
    known_hashes: dict[str, str] | None = None,
) -> dict:
    src = Path(src)
    dest = Path(dest)
    if not src.exists():
        raise XianError(f"输入不存在：{src}")

    if workers <= 0:
        workers = min(8, max(2, os.cpu_count() or 4))

    pattern = re.compile(match_regex, re.I) if match_regex else None

    if src.is_file():
        all_items = [(src.name, src, dest)]
        is_full_dir_sync = False
    else:
        all_items = []
        for path in sorted(src.rglob("*.lua")):
            if not path.is_file():
                continue
            rel_posix = path.relative_to(src).as_posix()
            if pattern and not pattern.search(rel_posix):
                continue
            all_items.append((rel_posix, path, dest / Path(rel_posix)))
        is_full_dir_sync = (limit is None) and (pattern is None)

    if limit is not None:
        all_items = all_items[:limit]

    dec_fp = decompiler_fingerprint(decompiler)
    cache_manifest_path = (dest.parent / f".{dest.name}.decompile_cache.json") if src.is_file() else (dest / ".decompile_cache.json")
    prev_cache = _load_cache_manifest(cache_manifest_path)
    next_cache: dict[str, dict] = {} if is_full_dir_sync else dict(prev_cache)

    # Clean stale `.lua` files in `dest` that were deleted or renamed in `src`
    stale_removed = 0
    if clean_stale and is_full_dir_sync and dest.is_dir():
        expected_rels = {rel for rel, _, _ in all_items}
        for existing in list(dest.rglob("*.lua")):
            if not existing.is_file():
                continue
            rel_existing = existing.relative_to(dest).as_posix()
            if rel_existing not in expected_rels:
                existing.unlink(missing_ok=True)
                stale_removed += 1

    pending: list[tuple[str, Path, Path, str, str, bool]] = []
    skipped = 0
    reused_shared_cache = 0
    recompiled_changed = 0
    needs_decompiler = False

    for rel_posix, path, target in all_items:
        bc_sha = (known_hashes or {}).get(rel_posix) or _sha256_file(path)
        with path.open("rb") as fh:
            is_lj = fh.read(3) == b"\x1bLJ"
        ckey = compute_decompile_cache_key(bc_sha, dec_fp, is_lj)
        prev = prev_cache.get(rel_posix)

        if (
            prev
            and prev.get("cache_key") == ckey
            and target.is_file()
            and target.stat().st_size == prev.get("out_size")
            and target.stat().st_size > 0
        ):
            skipped += 1
            next_cache[rel_posix] = prev
            continue

        # Check shared content-addressed cache if provided
        if shared_cache_dir is not None:
            shared_file = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.lua"
            if shared_file.is_file() and shared_file.stat().st_size > 0:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(shared_file, target)
                out_sz = target.stat().st_size
                next_cache[rel_posix] = {
                    "bytecode_sha256": bc_sha,
                    "cache_key": ckey,
                    "out_size": out_sz,
                    "lj": is_lj,
                }
                if prev is not None:
                    recompiled_changed += 1
                reused_shared_cache += 1
                skipped += 1
                continue

        if prev is not None or (target.is_file() and target.stat().st_size > 0):
            recompiled_changed += 1
        if is_lj:
            needs_decompiler = True
        pending.append((rel_posix, path, target, bc_sha, ckey, is_lj))

    if needs_decompiler and (not decompiler or not Path(decompiler).is_file()):
        raise EnvError("未配置可用的 LuaJIT 反编译器。配置 decompiler_path 后再运行。仓库不附带反编译器。")

    ok = fail = copied = 0
    errors: list[dict] = []
    manifest_records: list[dict] = []

    if pending:
        work_root = Path(tempfile.mkdtemp(prefix="xian-dec-pool-"))
        tls = threading.local()
        counter_lock = threading.Lock()
        seq = 0

        def _worker_dir() -> Path:
            w = getattr(tls, "dir", None)
            if w is None:
                w = work_root / f"w_{threading.get_ident()}"
                (w / "out").mkdir(parents=True, exist_ok=True)
                tls.dir = w
            return w

        def _one(item: tuple[str, Path, Path, str, str, bool]) -> tuple[str, str, str, bool, dict]:
            nonlocal seq
            rel_posix, path, target, bc_sha, ckey, is_lj = item
            with counter_lock:
                seq += 1
                token = f"f{seq}"
            rec = _run_decompiler(path, target, decompiler, _worker_dir(), token)
            rec["rel"] = rel_posix
            rec["bytecode_sha256"] = bc_sha
            return rel_posix, bc_sha, ckey, is_lj, rec

        try:
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                futures = [pool.submit(_one, item) for item in pending]
                for future in as_completed(futures):
                    try:
                        rel_posix, bc_sha, ckey, is_lj, record = future.result()
                    except EnvError:
                        raise
                    except Exception as exc:
                        fail += 1
                        errors.append({"err": str(exc)})
                        continue
                    manifest_records.append(record)
                    if record.get("ok"):
                        out_sz = record.get("size") or (Path(record["dst"]).stat().st_size if Path(record["dst"]).is_file() else 0)
                        next_cache[rel_posix] = {
                            "bytecode_sha256": bc_sha,
                            "cache_key": ckey,
                            "out_size": out_sz,
                            "lj": is_lj,
                        }
                        if shared_cache_dir is not None and out_sz > 0:
                            shared_file = Path(shared_cache_dir) / ckey[:2] / f"{ckey}.lua"
                            if not shared_file.is_file():
                                try:
                                    shared_file.parent.mkdir(parents=True, exist_ok=True)
                                    shutil.copyfile(record["dst"], shared_file)
                                except OSError:
                                    pass
                        if record.get("note") == "plaintext_copied":
                            copied += 1
                        else:
                            ok += 1
                    else:
                        fail += 1
                        errors.append(record)
        finally:
            shutil.rmtree(work_root, ignore_errors=True)

    if not src.is_file():
        _save_cache_manifest(cache_manifest_path, dec_fp, next_cache)
        if errors:
            (dest / "decompile_failures.json").write_text(
                json.dumps(errors, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        elif (dest / "decompile_failures.json").is_file():
            (dest / "decompile_failures.json").unlink(missing_ok=True)

    return {
        "ok": ok,
        "copied": copied,
        "skipped_existing": skipped,
        "reused_shared_cache": reused_shared_cache,
        "recompiled_changed": recompiled_changed,
        "stale_removed": stale_removed,
        "fail": fail,
        "pipeline_version": DECOMPILE_PIPELINE_VERSION,
        "decompiler_fingerprint": dec_fp,
        "errors": errors[:50],
    }
