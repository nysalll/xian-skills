"""Export textures, sprites, meshes, Prefab hierarchies, typetrees, audio, and video without silent collisions."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
from pathlib import Path

from xian_skills.assets.usm import demux_one
from xian_skills.errors import EnvError, XianError
from xian_skills.lua.decrypt import strip_unity_header

_INVALID = '<>:"/\\|?*'


def sanitize(name: str, limit: int = 80) -> str:
    cleaned = "".join("_" if ch in _INVALID or ord(ch) < 32 else ch for ch in str(name)).strip().strip(".")
    return (cleaned or "noname")[:limit]


def detect_audio_extension(blob: bytes, fallback_name: str = "") -> str:
    """Detect real audio container suffix from magic bytes or sample name."""
    lower_name = (fallback_name or "").lower()
    for ext in (".wav", ".ogg", ".mp3", ".m4a", ".fsb", ".acb", ".awb"):
        if lower_name.endswith(ext):
            return ext
    if blob.startswith(b"RIFF") and blob[8:12] == b"WAVE":
        return ".wav"
    if blob.startswith(b"OggS"):
        return ".ogg"
    if blob.startswith(b"FSB5") or blob.startswith(b"FSB4"):
        return ".fsb"
    if blob.startswith(b"ID3") or (len(blob) >= 2 and blob[0] == 0xFF and (blob[1] & 0xE0) == 0xE0):
        return ".mp3"
    if len(blob) >= 8 and blob[4:8] == b"ftyp":
        return ".m4a"
    if blob.startswith(b"@UTF"):
        return ".acb"
    return ".bin"


def _alloc_collision_free_path(
    folder: Path,
    stem: str,
    ext: str,
    bundle_label: str,
    path_id: int | str,
    content_sha256: str,
    seen_targets: dict[Path, str],
    *,
    dedupe_identical: bool = False,
) -> tuple[Path, str]:
    """Allocate an output path that NEVER silently overwrites a distinct asset.

    Returns `(target_path, status)` where `status` is `'primary'`, `'deduped_identical'`, or `'disambiguated_collision'`.
    """
    folder.mkdir(parents=True, exist_ok=True)
    primary = folder / f"{stem}{ext}"
    hash8 = content_sha256[:8]

    existing_sha = seen_targets.get(primary)
    if existing_sha is None and primary.is_file():
        existing_sha = hashlib.sha256(primary.read_bytes()).hexdigest()
        seen_targets[primary] = existing_sha

    if existing_sha is None:
        seen_targets[primary] = content_sha256
        return primary, "primary"

    if existing_sha == content_sha256 and dedupe_identical:
        return primary, "deduped_identical"

    b_tag = sanitize(bundle_label, limit=32)
    disamb = folder / f"{stem}__{b_tag}__{path_id}__{hash8}{ext}"
    seen_targets[disamb] = content_sha256
    return disamb, "disambiguated_collision"


def _extract_prefab_hierarchy(env) -> list[dict]:
    """Reconstruct GameObject / Transform / RectTransform parent-child trees inside an AssetBundle."""
    go_names: dict[int, str] = {}
    go_components: dict[int, list[str]] = {}
    transforms: dict[int, dict] = {}

    for obj in env.objects:
        tname = obj.type.name
        pid = obj.path_id
        try:
            if tname == "GameObject":
                tree = obj.read_typetree()
                go_names[pid] = str(tree.get("m_Name") or f"GameObject_{pid}")
            elif tname in ("Transform", "RectTransform"):
                tree = obj.read_typetree()
                go_ref = (tree.get("m_GameObject") or {}).get("m_PathID", 0)
                father_ref = (tree.get("m_Father") or {}).get("m_PathID", 0)
                children_refs = [
                    (ch or {}).get("m_PathID", 0)
                    for ch in (tree.get("m_Children") or [])
                    if isinstance(ch, dict)
                ]
                transforms[pid] = {
                    "transform_id": pid,
                    "type": tname,
                    "go_id": go_ref,
                    "father_id": father_ref,
                    "children_ids": children_refs,
                }
            elif tname == "MonoBehaviour":
                tree = obj.read_typetree()
                go_ref = (tree.get("m_GameObject") or {}).get("m_PathID", 0)
                if go_ref:
                    go_components.setdefault(go_ref, []).append(str(tree.get("m_Name") or "MonoBehaviour"))
        except Exception:
            continue

    def _build_node(tr_id: int, depth: int = 0) -> dict:
        tr = transforms.get(tr_id) or {}
        gid = tr.get("go_id", 0)
        node: dict = {
            "name": go_names.get(gid, f"Node_{tr_id}"),
            "gameobject_path_id": gid,
            "transform_type": tr.get("type", "Transform"),
        }
        if gid in go_components:
            node["scripts"] = go_components[gid]
        if depth < 24 and tr.get("children_ids"):
            node["children"] = [_build_node(cid, depth + 1) for cid in tr["children_ids"] if cid in transforms]
        return node

    roots = [tid for tid, tr in transforms.items() if not tr.get("father_id") or tr["father_id"] not in transforms]
    return [_build_node(rid) for rid in sorted(roots)]


def export_unity_file(
    path: Path,
    dest: Path,
    kinds: set[str],
    *,
    bundle_label: str = "",
    seen_targets: dict[Path, str] | None = None,
    dedupe_identical: bool = False,
) -> dict:
    try:
        import UnityPy
    except ImportError as exc:
        raise EnvError("缺少 UnityPy，无法导出贴图、网格、层级树或 Unity 音频。") from exc

    seen_targets = seen_targets if seen_targets is not None else {}
    b_label = bundle_label or Path(path).stem
    raw = strip_unity_header(Path(path).read_bytes())
    env = UnityPy.load(io.BytesIO(raw))

    saved = []
    dedup_records = []
    errors = []

    if "hierarchy" in kinds:
        try:
            trees = _extract_prefab_hierarchy(env)
            if trees:
                blob = json.dumps({"bundle": b_label, "roots": trees}, ensure_ascii=False, indent=2).encode("utf-8")
                sha = hashlib.sha256(blob).hexdigest()
                out, st = _alloc_collision_free_path(
                    dest / "hierarchy",
                    sanitize(b_label),
                    ".hierarchy.json",
                    b_label,
                    0,
                    sha,
                    seen_targets,
                    dedupe_identical=dedupe_identical,
                )
                if st != "deduped_identical":
                    out.write_bytes(blob)
                saved.append(str(out))
                dedup_records.append({"bundle": b_label, "type": "Hierarchy", "path_id": 0, "out": str(out), "sha256": sha, "status": st})
        except Exception as exc:
            errors.append({"type": "Hierarchy", "error": f"{type(exc).__name__}: {exc}"})

    for obj in env.objects:
        type_name = obj.type.name
        pid = obj.path_id
        try:
            if type_name in {"Texture2D", "Sprite"} and "texture" in kinds:
                data = obj.read()
                buf = io.BytesIO()
                data.image.save(buf, format="PNG")
                png_bytes = buf.getvalue()
                sha = hashlib.sha256(png_bytes).hexdigest()
                folder = dest / ("textures" if type_name == "Texture2D" else "sprites")
                stem = sanitize(getattr(data, "m_Name", "") or type_name)
                out, st = _alloc_collision_free_path(
                    folder, stem, ".png", b_label, pid, sha, seen_targets, dedupe_identical=dedupe_identical
                )
                if st != "deduped_identical":
                    out.write_bytes(png_bytes)
                saved.append(str(out))
                dedup_records.append({"bundle": b_label, "type": type_name, "name": stem, "path_id": pid, "out": str(out), "sha256": sha, "status": st})

            elif type_name == "Mesh" and "mesh" in kinds:
                mesh = obj.read()
                folder = dest / "meshes"
                stem = sanitize(getattr(mesh, "m_Name", "") or "mesh")
                exported = mesh.export() if hasattr(mesh, "export") else None
                if isinstance(exported, str):
                    raw_out = exported.encode("utf-8")
                    ext = ".obj"
                elif isinstance(exported, bytes):
                    raw_out = exported
                    ext = ".obj"
                else:
                    raw_out = json.dumps({"name": getattr(mesh, "m_Name", ""), "type": "Mesh"}, ensure_ascii=False).encode("utf-8")
                    ext = ".json"
                sha = hashlib.sha256(raw_out).hexdigest()
                out, st = _alloc_collision_free_path(
                    folder, stem, ext, b_label, pid, sha, seen_targets, dedupe_identical=dedupe_identical
                )
                if st != "deduped_identical":
                    out.write_bytes(raw_out)
                saved.append(str(out))
                dedup_records.append({"bundle": b_label, "type": "Mesh", "name": stem, "path_id": pid, "out": str(out), "sha256": sha, "status": st})

            elif type_name == "AudioClip" and "audio" in kinds:
                clip = obj.read()
                folder = dest / "audio"
                samples = getattr(clip, "samples", None) or {}
                if isinstance(samples, dict) and samples:
                    for sample_name, blob in samples.items():
                        b_bytes = blob if isinstance(blob, bytes) else bytes(blob)
                        ext = detect_audio_extension(b_bytes, sample_name)
                        base_n = Path(sample_name).stem if Path(sample_name).suffix else sample_name
                        stem = sanitize(base_n)
                        sha = hashlib.sha256(b_bytes).hexdigest()
                        out, st = _alloc_collision_free_path(
                            folder, stem, ext, b_label, pid, sha, seen_targets, dedupe_identical=dedupe_identical
                        )
                        if st != "deduped_identical":
                            out.write_bytes(b_bytes)
                        saved.append(str(out))
                        dedup_records.append({"bundle": b_label, "type": "AudioClip", "name": stem, "path_id": pid, "out": str(out), "sha256": sha, "status": st})
                else:
                    blob = getattr(clip, "m_AudioData", b"") or b""
                    if blob:
                        b_bytes = blob if isinstance(blob, bytes) else bytes(blob)
                        cname = getattr(clip, "m_Name", "") or "audio"
                        ext = detect_audio_extension(b_bytes, cname)
                        stem = sanitize(cname)
                        sha = hashlib.sha256(b_bytes).hexdigest()
                        out, st = _alloc_collision_free_path(
                            folder, stem, ext, b_label, pid, sha, seen_targets, dedupe_identical=dedupe_identical
                        )
                        if st != "deduped_identical":
                            out.write_bytes(b_bytes)
                        saved.append(str(out))
                        dedup_records.append({"bundle": b_label, "type": "AudioClip", "name": stem, "path_id": pid, "out": str(out), "sha256": sha, "status": st})

            elif type_name in {"MonoBehaviour", "TextAsset"} and "typetree" in kinds:
                tree = obj.read_typetree()
                raw_out = json.dumps(tree, ensure_ascii=False, indent=2, default=str).encode("utf-8")
                stem = sanitize(str(tree.get("m_Name") or f"{type_name}_{pid}"))
                sha = hashlib.sha256(raw_out).hexdigest()
                out, st = _alloc_collision_free_path(
                    dest / "typetrees", stem, ".typetree.json", b_label, pid, sha, seen_targets, dedupe_identical=dedupe_identical
                )
                if st != "deduped_identical":
                    out.write_bytes(raw_out)
                saved.append(str(out))
                dedup_records.append({"bundle": b_label, "type": type_name, "name": stem, "path_id": pid, "out": str(out), "sha256": sha, "status": st})
        except Exception as exc:
            errors.append({"type": type_name, "path_id": pid, "error": f"{type(exc).__name__}: {exc}"})

    return {"file": str(path), "saved": saved, "dedup_records": dedup_records, "errors": errors}


def decode_acb(acb: Path, dest: Path, vgmstream: Path) -> dict:
    if not vgmstream or not Path(vgmstream).is_file():
        raise EnvError("未配置 vgmstream。音频 bank 解码需要你自行准备 vgmstream-cli，仓库不附带该程序。")
    dest.mkdir(parents=True, exist_ok=True)
    template = str(dest / "?s_?n.wav")
    proc = subprocess.run(
        [str(vgmstream), "-s", "1", "-S", "0", "-o", template, str(acb)],
        capture_output=True,
        text=True,
        timeout=300,
        errors="replace",
    )
    files = sorted(path.name for path in dest.glob("*.wav"))
    log = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if proc.returncode != 0 and not files:
        return {"bank": acb.name, "status": "error", "error": log[:300], "files": []}
    return {"bank": acb.name, "status": "ok" if files else "empty", "files": files, "error": None if files else log[:200]}


def transcode_ivf(path: Path, ffmpeg: Path) -> dict:
    if not ffmpeg or not Path(ffmpeg).is_file():
        found = shutil.which("ffmpeg")
        if not found:
            return {"file": str(path), "status": "missing_deps", "error": "没有 ffmpeg，已保留 .ivf"}
        ffmpeg = Path(found)
    out = path.with_suffix(".mp4")
    proc = subprocess.run(
        [str(ffmpeg), "-y", "-i", str(path), str(out)],
        capture_output=True,
        text=True,
        errors="replace",
    )
    return {"file": str(out), "status": "ok" if proc.returncode == 0 and out.is_file() else "error", "error": (proc.stderr or "")[-200:]}


def export_path(
    src: Path,
    dest: Path,
    kind: str = "all",
    vgmstream: str = "",
    ffmpeg: str = "",
    limit: int | None = None,
    *,
    dedupe_identical: bool = False,
) -> dict:
    src = Path(src)
    dest = Path(dest)
    if not src.exists():
        raise XianError(f"输入不存在：{src}")
    kinds = {"texture", "mesh", "audio", "video"} if kind == "all" else {kind}
    files = [src] if src.is_file() else sorted(path for path in src.rglob("*") if path.is_file())
    if limit is not None:
        files = files[:limit]

    seen_targets: dict[Path, str] = {}
    all_dedup_records: list[dict] = []
    report = {"saved": [], "videos": [], "audio": [], "errors": [], "skipped": []}
    unity_kinds = {"texture", "mesh", "audio", "hierarchy", "typetree"}

    for path in files:
        suffix = path.suffix.lower()
        # Note: Warehouse blob files have no suffix (`blobs/ab/abcdef...`); treat unknown-suffix UnityFS / m71 header files as `.unity3d`!
        is_unity_blob = suffix == ".unity3d"
        if not is_unity_blob and suffix == "" and (kinds & unity_kinds):
            try:
                with path.open("rb") as fh:
                    head20 = fh.read(20)
                if b"UnityFS" in head20:
                    is_unity_blob = True
            except OSError:
                pass

        try:
            if is_unity_blob and (kinds & unity_kinds):
                result = export_unity_file(
                    path,
                    dest,
                    kinds,
                    bundle_label=path.stem,
                    seen_targets=seen_targets,
                    dedupe_identical=dedupe_identical,
                )
                report["saved"].extend(result["saved"])
                all_dedup_records.extend(result["dedup_records"])
                report["errors"].extend(result["errors"])
            elif suffix == ".usm" and "video" in kinds:
                result = demux_one(str(path), str(dest / "video"))
                report["videos"].append(result)
                if ffmpeg or shutil.which("ffmpeg"):
                    for item in result.get("outputs") or []:
                        if item["name"].endswith(".ivf"):
                            report["videos"].append(
                                transcode_ivf(dest / "video" / item["name"], Path(ffmpeg) if ffmpeg else Path(shutil.which("ffmpeg")))
                            )
            elif suffix == ".acb" and "audio" in kinds:
                report["audio"].append(decode_acb(path, dest / "audio_cri" / sanitize(path.stem), Path(vgmstream) if vgmstream else Path("")))
            else:
                report["skipped"].append(path.name)
        except EnvError:
            raise
        except Exception as exc:
            report["errors"].append({"file": str(path), "error": f"{type(exc).__name__}: {exc}"})

    collisions_disambiguated = sum(1 for r in all_dedup_records if r.get("status") == "disambiguated_collision")
    identical_deduped = sum(1 for r in all_dedup_records if r.get("status") == "deduped_identical")
    unique_files_written = len(set(report["saved"]))

    if all_dedup_records:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "dedup_manifest.json").write_text(
            json.dumps(
                {
                    "total_objects_exported": len(all_dedup_records),
                    "unique_files_on_disk": unique_files_written,
                    "collisions_disambiguated": collisions_disambiguated,
                    "identical_deduped": identical_deduped,
                    "records": all_dedup_records,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    report["unique_files_on_disk"] = unique_files_written
    report["collisions_disambiguated"] = collisions_disambiguated
    report["identical_deduped"] = identical_deduped
    report["skipped_count"] = len(report["skipped"])
    report["skipped"] = report["skipped"][:20]
    return report
