"""Decrypt local Lua AssetBundle text assets and normalize logical script identity.

The repeating XOR only transforms bundles the user already extracted from a
client they can access. It does not log in, bypass anti-cheat, or talk to a
game server.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
from pathlib import Path

from xian_skills.errors import EnvError, XianError

KEY = b"m71"


def xor_m71(data: bytes) -> bytes:
    key = KEY
    return bytes(data[index] ^ key[index % 3] for index in range(len(data)))


def strip_unity_header(data: bytes) -> bytes:
    if len(data) > 19 and data[12:19] == b"UnityFS":
        return data[12:]
    index = data.find(b"UnityFS")
    if 0 <= index <= 64:
        return data[index:]
    return data


def sanitize(name: str) -> str:
    cleaned = "".join(ch if (ch.isprintable() and ch not in '<>:"|?*\\/') else "_" for ch in name)
    cleaned = cleaned.strip(" .") or "unknown"
    return cleaned[:180]


def _uleb(data: bytes, pos: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while pos < len(data):
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
        if shift > 28:
            break
    return value, pos


def parse_lj_header(data: bytes) -> dict | None:
    if not data.startswith(b"\x1bLJ") or len(data) < 5:
        return None
    flags = data[4]
    info = {"magic": "LJ", "version": data[3], "flags": flags}
    # LuaJIT chunk name is a ULEB length followed by that many bytes, unless stripped.
    if not (flags & 0x02) and len(data) > 5:
        length, pos = _uleb(data, 5)
        if 0 < length < 240 and pos + length <= len(data):
            info["path"] = data[pos : pos + length].decode("utf-8", "ignore")
            return info
    at = data.find(b"@", 0, 80)
    if at >= 0:
        end = data.find(b"\x00", at)
        if end < 0:
            end = min(len(data), at + 80)
        info["path"] = data[at:end].decode("utf-8", "ignore")
    return info


def normalize_logical_leaf(fname: str) -> str:
    """Strip bytecode trailing collision/repack suffix after `.lua` (e.g. `reward_part2.lua4` -> `reward_part2.lua`)."""
    raw = sanitize(fname)
    if "__" in raw:
        prefix = raw.split("__", 1)[0]
        if prefix:
            raw = prefix
    idx = raw.lower().find(".lua")
    if idx >= 0:
        return raw[: idx + 4]
    return f"{raw}.lua"


def normalize_lua_identity(info: dict | None, asset_name: str) -> dict:
    """Resolve canonical module, logical leaf, and logical relative path for a decoded Lua asset."""
    raw_path = (info.get("path") if info else None) or ""
    if raw_path:
        parts = [sanitize(p) for p in raw_path.lstrip("@").replace("/", "\\").split("\\") if p]
    else:
        parts = []

    if len(parts) >= 2:
        top_mod = parts[0]
        raw_leaf = parts[-1]
        sub_parts = parts[1:-1]
    elif len(parts) == 1:
        top_mod = "unknown"
        raw_leaf = parts[0]
        sub_parts = []
    else:
        top_mod = "unknown"
        raw_leaf = sanitize(asset_name if str(asset_name).endswith(".lua") else f"{asset_name}.lua")
        sub_parts = []

    phys_leaf = raw_leaf if raw_leaf.lower().endswith(".lua") else f"{raw_leaf}.lua"
    log_leaf = normalize_logical_leaf(raw_leaf)

    # All 3,400+ config_lua tables have globally unique leaf names; keep config_lua flat
    # while preserving subdirectories (e.g. `managers/pet/init.lua`) for logic modules.
    if top_mod.lower() == "config_lua":
        logical_rel = f"config_lua/{log_leaf}"
        rel_dir = "config_lua"
    else:
        rel_dir = "/".join([top_mod, *sub_parts]) if sub_parts else top_mod
        logical_rel = f"{rel_dir}/{log_leaf}"

    return {
        "module": top_mod,
        "rel_dir": rel_dir,
        "physical_leaf": phys_leaf,
        "logical_leaf": log_leaf,
        "logical_rel": logical_rel,
        "raw_chunk_path": raw_path or None,
    }


def _output_name(info: dict | None, asset_name: str, bundle_stem: str, used: set[str]) -> tuple[str, str, dict]:
    ident = normalize_lua_identity(info, asset_name)
    rel_dir = ident["rel_dir"]
    fname = ident["logical_leaf"] if ident["module"].lower() == "config_lua" else ident["physical_leaf"]
    rel = f"{rel_dir}/{fname}"
    if rel.lower() in used:
        fname = sanitize(fname[:-4] + "__" + bundle_stem) + ".lua"
        rel = f"{rel_dir}/{fname}"
    used.add(rel.lower())
    return rel_dir, fname, ident


def extract_textassets_bytes(raw_bundle: bytes, bundle_label: str = "bundle") -> list[tuple[str, bytes]]:
    try:
        import UnityPy
    except ImportError as exc:
        raise EnvError("缺少 UnityPy。在项目虚拟环境里执行 pip install UnityPy") from exc
    stripped = strip_unity_header(raw_bundle)
    try:
        env = UnityPy.load(io.BytesIO(stripped))
    except Exception as exc:
        raise XianError(f"无法读取 AssetBundle {bundle_label}：{exc}", code=3) from exc
    found = []
    for obj in env.objects:
        if obj.type.name != "TextAsset":
            continue
        data = obj.read()
        script = data.m_Script
        if isinstance(script, str):
            script = script.encode("utf-8", "surrogateescape")
        found.append((getattr(data, "m_Name", None) or "unknown", bytes(script)))
    return found


def extract_textassets(path: Path) -> list[tuple[str, bytes]]:
    path = Path(path)
    return extract_textassets_bytes(path.read_bytes(), bundle_label=path.name)


def decode_raw(data: bytes) -> bytes:
    return xor_m71(data)


def extract_strings_from_lj(data: bytes) -> list[str]:
    """Extract printable ASCII and UTF-8 Chinese strings directly from decoded LuaJIT bytecode."""
    strings: list[str] = []
    for match in re.finditer(rb"[\x20-\x7e]{4,}", data):
        strings.append(match.group().decode("ascii", "ignore"))
    for match in re.finditer(rb"(?:[\xC2-\xF4][\x80-\xBF]+){2,}", data):
        try:
            strings.append(match.group().decode("utf-8"))
        except UnicodeDecodeError:
            pass
    return strings


def decode_tree(
    src: Path,
    dest: Path,
    tag: str = "Lua64",
    limit: int | None = None,
    *,
    clean: bool = True,
) -> dict:
    src = Path(src)
    dest = Path(dest)
    if src.is_file():
        files = [src]
    elif src.is_dir():
        files = sorted(path for path in src.iterdir() if path.name.endswith(".unity3d"))
    else:
        raise XianError(f"输入不存在：{src}")
    if limit is not None:
        files = files[:limit]

    out_root = dest / tag
    stale_cleaned = False
    if clean and limit is None and src.is_dir() and out_root.is_dir():
        shutil.rmtree(out_root, ignore_errors=True)
        stale_cleaned = True

    stats = {
        "bundles": 0,
        "assets": 0,
        "lj": 0,
        "fail": 0,
        "not_lj": 0,
        "stale_cleaned": stale_cleaned,
    }
    index = []
    used: set[str] = set()

    for bundle in files:
        stats["bundles"] += 1
        try:
            assets = extract_textassets(bundle)
        except Exception:
            stats["fail"] += 1
            continue
        for name, raw in assets:
            stats["assets"] += 1
            decoded = xor_m71(raw)
            info = parse_lj_header(decoded)
            rel_dir, fname, ident = _output_name(info, name, bundle.stem, used)
            rel_posix = f"{rel_dir}/{fname}"
            out_path = out_root / Path(rel_posix)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(decoded)
            is_lj = decoded.startswith(b"\x1bLJ")
            stats["lj" if is_lj else "not_lj"] += 1
            index.append(
                {
                    "name": name,
                    "bundle": bundle.name,
                    "out": str(out_path),
                    "rel": rel_posix,
                    "logical_rel": ident["logical_rel"],
                    "module": ident["module"],
                    "sha256": hashlib.sha256(decoded).hexdigest(),
                    "size": len(decoded),
                    "lj": is_lj,
                    "path": ident["raw_chunk_path"],
                }
            )
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"index_{tag}.json").write_text(
        json.dumps({"stats": stats, "files": index}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return stats


def fallback_strings(data: bytes) -> list[str]:
    return extract_strings_from_lj(data)
