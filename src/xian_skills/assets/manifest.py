"""Locate logical Unity asset paths (`Assets/UI/Icons/...`) via `assets_manifest.json`."""

from __future__ import annotations

import json
import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.storage.warehouse import Warehouse, latest_complete


def _bundle_entry_name(entry: object) -> str:
    if isinstance(entry, dict):
        return str(entry.get("name") or entry.get("file") or entry.get("bundle") or "")
    return str(entry or "")


def load_assets_manifest(
    *,
    manifest_path: Path | None = None,
    warehouse: Warehouse | None = None,
    channel: str = "official",
    snapshot: str = "latest",
) -> tuple[dict, dict | None]:
    """Load `assets_manifest.json` from an explicit file/directory or directly from a Warehouse snapshot."""
    if manifest_path is not None:
        mp = Path(manifest_path)
        if mp.is_dir():
            if (mp / "assets_manifest.json").is_file():
                mp = mp / "assets_manifest.json"
            elif (mp / "files" / "assets_manifest.json").is_file():
                mp = mp / "files" / "assets_manifest.json"
        if not mp.is_file():
            raise XianError(f"未找到 assets_manifest.json：{mp}")
        return json.loads(mp.read_text(encoding="utf-8")), None

    if warehouse is None:
        raise XianError("请通过 --manifest 指定 assets_manifest.json，或先同步客户端快照后使用 --channel。")

    snap = (latest_complete(warehouse, channel) or warehouse.latest_snapshot(channel)) if snapshot == "latest" else warehouse.read_snapshot(channel, snapshot)
    if snap is None:
        raise XianError(f"渠道 {channel} 尚无本地快照，无法读取 assets_manifest.json。", code=2)

    entry = next((f for f in (snap.get("files") or []) if f.get("rel") == "assets_manifest.json"), None)
    if entry is None:
        raise XianError(f"快照 {snap.get('id')} 中不含 assets_manifest.json。", code=2)

    blob = warehouse.blob_path(entry["sha256"])
    if not blob.is_file():
        raise XianError(f"快照 {snap.get('id')} 缺少 assets_manifest.json 对应的 blob 文件。", code=3)
    return json.loads(blob.read_text(encoding="utf-8")), snap


def locate_assets(
    query: str,
    *,
    manifest_path: Path | None = None,
    bundle_dir: Path | None = None,
    warehouse: Warehouse | None = None,
    channel: str = "official",
    snapshot: str = "latest",
    regex: bool = False,
    limit: int = 50,
) -> dict:
    """Resolve logical asset paths matching `query` -> owning `.unity3d` bundle and local blob/file path."""
    if not query or not query.strip():
        raise XianError("资源检索词不能为空")

    man, snap = load_assets_manifest(
        manifest_path=manifest_path,
        warehouse=warehouse,
        channel=channel,
        snapshot=snapshot,
    )
    assets_map = man.get("assets") if isinstance(man, dict) else None
    bundles_list = man.get("bundles") if isinstance(man, dict) else None
    if not isinstance(assets_map, dict) or not isinstance(bundles_list, list):
        raise XianError("assets_manifest.json 结构无法识别（缺少 assets 映射或 bundles 列表）。")

    snap_file_index: dict[str, dict] = {}
    if snap is not None:
        for f in snap.get("files") or []:
            rel = str(f.get("rel") or "")
            snap_file_index[rel] = f
            snap_file_index[Path(rel).name] = f

    if bundle_dir is None and manifest_path is not None:
        mp = Path(manifest_path)
        parent = mp if mp.is_dir() else mp.parent
        if (parent / "Bundle").is_dir():
            bundle_dir = parent / "Bundle"
        elif (parent / "files" / "Bundle").is_dir():
            bundle_dir = parent / "files" / "Bundle"

    rx = re.compile(query if regex else re.escape(query), re.I)
    hits = []
    total_matched = 0

    for asset_path, b_idx in assets_map.items():
        if not rx.search(asset_path):
            continue
        total_matched += 1
        if len(hits) >= limit:
            continue
        b_name = ""
        if isinstance(b_idx, int) and 0 <= b_idx < len(bundles_list):
            b_name = _bundle_entry_name(bundles_list[b_idx])
        bundle_rel = f"Bundle/{b_name}" if b_name and not b_name.startswith("Bundle/") else b_name

        resolved_path = None
        origin = None
        if bundle_dir is not None and b_name:
            cand = Path(bundle_dir) / Path(b_name).name
            if cand.is_file():
                resolved_path = str(cand)
                origin = "bundle_dir"
        if resolved_path is None and warehouse is not None and b_name:
            fmeta = snap_file_index.get(bundle_rel) or snap_file_index.get(Path(b_name).name)
            if fmeta and fmeta.get("sha256"):
                bp = warehouse.blob_path(fmeta["sha256"])
                if bp.is_file():
                    resolved_path = str(bp)
                    origin = fmeta.get("origin") or "warehouse_blob"

        hits.append(
            {
                "asset_path": asset_path,
                "bundle_index": b_idx,
                "bundle_name": b_name,
                "bundle_rel": bundle_rel,
                "local_bundle_path": resolved_path,
                "source_origin": origin,
            }
        )

    return {
        "q": query,
        "regex": regex,
        "channel": snap.get("channel") or channel if snap else None,
        "snapshot": snap.get("id") if snap else None,
        "version": snap.get("version") if snap else None,
        "total_assets_in_manifest": len(assets_map),
        "total_bundles_in_manifest": len(bundles_list),
        "matched_count": total_matched,
        "hits": hits,
    }
