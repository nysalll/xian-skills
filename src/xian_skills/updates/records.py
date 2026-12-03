"""Record-level table comparison with suffix-drift pairing and `*_partN` shard-group merging."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.lua.decrypt import normalize_logical_leaf
from xian_skills.lua.diagnostics import check_corpus_completeness

SYSTEM_TOKENS = (
    ("道具", ("item",)),
    ("奖励", ("reward",)),
    ("活动与抽奖", ("activity", "huodong", "lottery", "xian_zang", "xianzang", "festival", "yuandan", "chunjie")),
    ("礼包与充值", ("gift", "charge", "battle_pass", "zhanling", "shop", "exchange")),
    ("神通与状态", ("shentong", "skill", "status")),
    ("功法", ("gongfa", "xinfa", "inner_skill")),
    ("战斗与属性系数", ("calc", "attrib", "std_base_level")),
    ("古宝", ("gubao",)),
    ("法宝与铸宝", ("talisman",)),
    ("词条与仙魔", ("affix", "xianmo")),
    ("灵兽与血脉", ("pet",)),
    ("仙友", ("celebrity",)),
    ("道宝", ("daobao",)),
    ("小世界与投影", ("world", "project", "benyuan")),
    ("领域与玄晶", ("lingyu", "field_stone")),
    ("秘境与宗门", ("temple", "sect", "gang", "monster")),
    ("外观与时装", ("dress", "avatar", "title", "fullscreen_ui")),
    ("成就与任务", ("achieve", "mission", "task")),
    ("天道与论剑", ("tiandao", "arena", "pk", "qualif")),
    ("丹药与洞府", ("elixir", "ashram", "plant", "equip")),
    ("文案与图标", ("talk", "helper_tip", "icon_path", "language", "sound")),
)

_SKIP_JSON = {"catalog.json", "master_index.json", "function_index.json", "constants_index.json", "build_report.json"}
_RE_SHARD_STEM = re.compile(r"^(?P<base>.+)_part(?P<idx>\d+)\.lua$", re.I)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_table_stem(filename: str) -> str:
    base = filename[:-5] if filename.endswith(".json") else filename
    return normalize_logical_leaf(base)


def split_shard_group(canonical_stem: str) -> tuple[str | None, int | None]:
    m = _RE_SHARD_STEM.match(canonical_stem)
    if not m:
        return None, None
    return f"{m.group('base')}.lua", int(m.group("idx"))


def _keysort(x: object) -> tuple[bool, int | str]:
    s = str(x)
    is_int = s.lstrip("-").isdigit() and s not in ("", "-")
    return (not is_int, int(s) if is_int else s)


def _load_raw_data(path: Path) -> object:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def _load(path: Path) -> dict:
    data = _load_raw_data(Path(path))
    if isinstance(data, dict):
        return data
    raise XianError(f"无法按键值记录比较（顶层为 {type(data).__name__}）：{path}")


def _system(rel: str) -> str:
    text = rel.lower()
    for label, tokens in SYSTEM_TOKENS:
        if any(token in text for token in tokens):
            return label
    return "其他系统配置"


def _diff_dict_data(left_data: dict, right_data: dict, sample: int = 20) -> dict:
    left_norm = {str(k): v for k, v in left_data.items()}
    right_norm = {str(k): v for k, v in right_data.items()}
    left_ids = set(left_norm.keys())
    right_ids = set(right_norm.keys())
    added = sorted(right_ids - left_ids, key=_keysort)
    removed = sorted(left_ids - right_ids, key=_keysort)
    changed = []
    for key in sorted(left_ids & right_ids, key=_keysort):
        old = left_norm[key]
        new = right_norm[key]
        if old == new:
            continue
        fields = []
        if isinstance(old, dict) and isinstance(new, dict):
            fields = sorted(str(field) for field in set(old) | set(new) if old.get(field) != new.get(field))
        changed.append({"id": key, "fields": fields[:12]})
    return {
        "added": len(added),
        "removed": len(removed),
        "changed": len(changed),
        "left_records": len(left_ids),
        "right_records": len(right_ids),
        "added_ids": added[:sample],
        "removed_ids": removed[:sample],
        "changed_sample": changed[:sample],
    }


def diff_records(left: Path, right: Path, sample: int = 20) -> dict:
    left_data = _load(Path(left))
    right_data = _load(Path(right))
    return _diff_dict_data(left_data, right_data, sample=sample)


def _index_table_dir(root: Path) -> dict[str, Path]:
    """Index exported `.json` tables by canonical stem (preferring `Lua64` over `Lua32` if legacy dual-dir is given)."""
    # Auto-descend into `<root>/tables` if user passed a `lua build` workspace root
    scan_root = root / "tables" if (root / "tables").is_dir() else root
    chosen: dict[str, tuple[int, Path]] = {}
    for p in sorted(scan_root.rglob("*.json")):
        if not p.is_file() or p.name.startswith(".") or p.name.startswith("_") or p.name in _SKIP_JSON:
            continue
        rel_parts = p.relative_to(scan_root).parts
        rank = 0 if "Lua64" in rel_parts else (2 if "Lua32" in rel_parts else 1)
        st = canonical_table_stem(p.name)
        prev = chosen.get(st)
        if prev is None or rank < prev[0]:
            chosen[st] = (rank, p)
    return {k: v[1] for k, v in chosen.items()}


def _merge_shard_dicts(shard_files: list[tuple[int, Path]]) -> tuple[dict | None, list[str]]:
    """Merge shard rows. Conflicting values for the same key are recorded and last shard wins.

    A zero record-diff after last-wins is not a clean result when `overlaps` is non-empty:
    an earlier shard can change while a later duplicate keeps the compared value identical.
    """
    merged: dict[str, object] = {}
    overlaps: list[str] = []
    for _idx, fpath in sorted(shard_files, key=lambda x: x[0]):
        data = _load_raw_data(fpath)
        if not isinstance(data, dict):
            return None, ["non_dict_shard"]
        for k, v in data.items():
            sk = str(k)
            if sk in merged and merged[sk] != v:
                overlaps.append(sk)
            merged[sk] = v
    return merged, overlaps


def diff_table_tree(
    left: Path,
    right: Path,
    left_meta: dict,
    right_meta: dict,
    relation: str,
    *,
    merge_shards: bool = True,
    sample: int = 20,
) -> dict:
    left = Path(left)
    right = Path(right)
    if not left.is_dir():
        raise XianError(f"左侧目录不存在：{left}")
    if not right.is_dir():
        raise XianError(f"右侧目录不存在：{right}")

    left_stems = _index_table_dir(left)
    right_stems = _index_table_dir(right)

    left_comp = check_corpus_completeness(None, left / "tables" if (left / "tables").is_dir() else left)
    right_comp = check_corpus_completeness(None, right / "tables" if (right / "tables").is_dir() else right)
    completeness_warnings: list[str] = []
    if left_comp.get("present_table_count", 0) >= 50 and left_comp.get("missing_apk_canaries"):
        completeness_warnings.append("左侧导表缺少底包里常见的 celebrity.lua 或 achieve.lua，不能把这些表的差异写成右侧新增。")
    if right_comp.get("present_table_count", 0) >= 50 and right_comp.get("missing_apk_canaries"):
        completeness_warnings.append("右侧导表缺少底包里常见的 celebrity.lua 或 achieve.lua，不能把缺表写成版本删除。")

    # Track suffix-drifted renames (`dress_new_part2.lua_.lua.json` -> `dress_new_part2.lua!.lua.json`)
    renamed_files = []
    for st in sorted(set(left_stems) & set(right_stems)):
        ln = left_stems[st].name
        rn = right_stems[st].name
        if ln != rn:
            renamed_files.append({"stem": st, "left_file": ln, "right_file": rn})

    # Group `*_partN` shards when `merge_shards=True`
    shard_groups_left: dict[str, list[tuple[int, Path]]] = defaultdict(list)
    shard_groups_right: dict[str, list[tuple[int, Path]]] = defaultdict(list)
    consumed_stems: set[str] = set()

    if merge_shards:
        all_stems = set(left_stems) | set(right_stems)
        candidate_bases: set[str] = set()
        for st in all_stems:
            gbase, gidx = split_shard_group(st)
            if gbase is not None and gidx is not None:
                candidate_bases.add(gbase)

        for gbase in sorted(candidate_bases):
            l_parts = []
            r_parts = []
            for st, p in left_stems.items():
                gb, gi = split_shard_group(st)
                if gb == gbase and gi is not None:
                    l_parts.append((gi, p))
                    consumed_stems.add(st)
            for st, p in right_stems.items():
                gb, gi = split_shard_group(st)
                if gb == gbase and gi is not None:
                    r_parts.append((gi, p))
                    consumed_stems.add(st)
            # Also absorb 0-entry `runtime_generated` `<base>.lua` loader stub if present alongside its shards
            for side_stems in (left_stems, right_stems):
                if gbase in side_stems:
                    try:
                        stub_payload = json.loads(side_stems[gbase].read_text(encoding="utf-8"))
                        if isinstance(stub_payload, dict) and stub_payload.get("entries", 0) == 0:
                            consumed_stems.add(gbase)
                    except Exception:
                        pass
            shard_groups_left[gbase] = sorted(l_parts, key=lambda x: x[0])
            shard_groups_right[gbase] = sorted(r_parts, key=lambda x: x[0])

    rows: list[dict] = []
    merged_groups_summary: list[dict] = []

    # 1. Compare merged shard groups (`reward.lua`, `dress_new.lua`, `inner_skill_levels.lua`, ...)
    for gbase in sorted(set(shard_groups_left) | set(shard_groups_right)):
        l_parts = shard_groups_left.get(gbase) or []
        r_parts = shard_groups_right.get(gbase) or []
        if not l_parts and r_parts:
            rows.append(
                {
                    "table": gbase,
                    "system": _system(gbase),
                    "status": "added",
                    "merged_shards_right": len(r_parts),
                }
            )
            continue
        if l_parts and not r_parts:
            rows.append(
                {
                    "table": gbase,
                    "system": _system(gbase),
                    "status": "removed",
                    "merged_shards_left": len(l_parts),
                }
            )
            continue

        # Fast skip if exact same shard indices & byte hashes
        if len(l_parts) == len(r_parts) and all(
            li == ri and lp.stat().st_size == rp.stat().st_size and _sha256_file(lp) == _sha256_file(rp)
            for (li, lp), (ri, rp) in zip(l_parts, r_parts)
        ):
            continue

        l_merged, l_ov = _merge_shard_dicts(l_parts)
        r_merged, r_ov = _merge_shard_dicts(r_parts)
        if l_merged is not None and r_merged is not None:
            detail = _diff_dict_data(l_merged, r_merged, sample=sample)
            merged_groups_summary.append(
                {
                    "group_table": gbase,
                    "shards_left": len(l_parts),
                    "shards_right": len(r_parts),
                    "added": detail["added"],
                    "removed": detail["removed"],
                    "changed": detail["changed"],
                }
            )
            conflict_ids = sorted(set(l_ov + r_ov), key=_keysort)
            if detail["added"] or detail["removed"] or detail["changed"] or conflict_ids:
                rows.append(
                    {
                        "table": gbase,
                        "system": _system(gbase),
                        "status": "shard_conflict" if conflict_ids and not (detail["added"] or detail["removed"] or detail["changed"]) else "changed",
                        "merged_shards": [len(l_parts), len(r_parts)],
                        "shard_overlaps": len(conflict_ids),
                        "shard_conflict_ids": conflict_ids[:sample],
                        "shard_conflict_note": (
                            "同一主键在多个分片里的值不一致。合表对比保留较后分片的值，不能把净增删改当成完整结论。"
                            if conflict_ids
                            else ""
                        ),
                        **detail,
                    }
                )
        else:
            # Non-dict list shards fallback: compare per shard
            for idx_p, lp in l_parts:
                st_sub = f"{gbase[:-4]}_part{idx_p}.lua"
                consumed_stems.discard(st_sub)
            for idx_p, rp in r_parts:
                st_sub = f"{gbase[:-4]}_part{idx_p}.lua"
                consumed_stems.discard(st_sub)

    # 2. Compare standalone canonical tables
    remaining_stems = sorted((set(left_stems) | set(right_stems)) - consumed_stems)
    for st in remaining_stems:
        lp = left_stems.get(st)
        rp = right_stems.get(st)
        if lp is None and rp is not None:
            rows.append({"table": st, "right_file": rp.name, "system": _system(st), "status": "added"})
            continue
        if rp is None and lp is not None:
            rows.append({"table": st, "left_file": lp.name, "system": _system(st), "status": "removed"})
            continue
        assert lp is not None and rp is not None
        if lp.stat().st_size == rp.stat().st_size and _sha256_file(lp) == _sha256_file(rp):
            continue
        try:
            l_raw = _load_raw_data(lp)
            r_raw = _load_raw_data(rp)
        except (OSError, json.JSONDecodeError) as exc:
            rows.append({"table": st, "system": _system(st), "status": "unreadable", "error": str(exc)})
            continue

        if isinstance(l_raw, dict) and isinstance(r_raw, dict):
            detail = _diff_dict_data(l_raw, r_raw, sample=sample)
            if detail["added"] or detail["removed"] or detail["changed"]:
                rows.append({"table": st, "system": _system(st), "status": "changed", **detail})
        elif isinstance(l_raw, list) and isinstance(r_raw, list):
            if l_raw != r_raw:
                rows.append(
                    {
                        "table": st,
                        "system": _system(st),
                        "status": "changed_list",
                        "left_len": len(l_raw),
                        "right_len": len(r_raw),
                        "added": max(0, len(r_raw) - len(l_raw)),
                        "removed": max(0, len(l_raw) - len(r_raw)),
                        "changed": 1,
                    }
                )
        elif l_raw != r_raw:
            rows.append({"table": st, "system": _system(st), "status": "changed_scalar", "added": 0, "removed": 0, "changed": 1})

    base_warn = (
        "这是两个渠道同一时期客户端的横向差异，不能把它写成某一边的历史更新说明。"
        if relation == "cross-channel"
        else "这是同一渠道两份快照的比较（已自动执行字节码后缀漂移配对与 *_partN 分片合表去假阳性）。"
    )
    if completeness_warnings:
        base_warn = base_warn + " 注意：" + " ".join(completeness_warnings)

    return {
        "relation": relation,
        "left": left_meta,
        "right": right_meta,
        "warning": base_warn,
        "completeness_warnings": completeness_warnings,
        "summary": {
            "left_stems": len(left_stems),
            "right_stems": len(right_stems),
            "suffix_renamed_pairs": len(renamed_files),
            "shard_groups_checked": len(set(shard_groups_left) | set(shard_groups_right)),
            "changed_or_added_tables": len(rows),
        },
        "renamed_files": renamed_files,
        "merged_shard_groups": merged_groups_summary,
        "tables": rows,
    }


def same_channel_history(snapshots: list[dict]) -> dict:
    versions = []
    incomplete_skipped = 0
    for snap in snapshots:
        if snap.get("complete") is not True or snap.get("incomplete"):
            incomplete_skipped += 1
            continue
        version = snap.get("version")
        if version and version not in versions:
            versions.append(version)
    return {
        "comparable": len(versions) >= 2,
        "versions": versions,
        "incomplete_snapshots_skipped": incomplete_skipped,
        "reason": None if len(versions) >= 2 else "同一渠道目前少于两个完整客户端版本快照（incomplete 局部快照不参与版本比较），不能把跨渠道差异说成历史更新。",
    }


def to_markdown(report: dict) -> str:
    summ = report.get("summary") or {}
    lines = [
        "# 配置表精确差异审计",
        "",
        f"- 关系：`{report['relation']}`",
        f"- 左侧：`{report['left']}`",
        f"- 右侧：`{report['right']}`",
        f"- 逻辑表总数：`{summ.get('left_stems', 0)} -> {summ.get('right_stems', 0)}` | 仅字节码尾缀漂移自动配对：`{summ.get('suffix_renamed_pairs', 0)}` 对 | 有实质差异的表/合表组：`{summ.get('changed_or_added_tables', 0)}` 个",
        f"- 说明：{report['warning']}",
        "",
    ]

    if report.get("renamed_files"):
        lines.extend(["## 字节码后缀漂移配对（非新增/删除表）", ""])
        for rf in report["renamed_files"][:25]:
            lines.append(f"- `{rf['stem']}`: `{rf['left_file']}` -> `{rf['right_file']}`")
        lines.append("")

    for row in report["tables"]:
        shard_note = f" (合并分片 {row['merged_shards'][0]}->{row['merged_shards'][1]})" if row.get("merged_shards") else ""
        if row["status"] in ("changed", "shard_conflict"):
            conflict_note = ""
            if row.get("shard_overlaps"):
                conflict_note = f"，分片主键冲突 **{row['shard_overlaps']}**（样本 `{row.get('shard_conflict_ids', [])[:8]}`）"
            lines.append(
                f"- [{row['system']}] `{row['table']}`{shard_note}：新增记录 **{row['added']}**，删除 **{row['removed']}**，字段变化 **{row['changed']}**{conflict_note} (样本新增 ID: `{row.get('added_ids', [])[:8]}`)"
            )
        elif row["status"] == "changed_list":
            lines.append(
                f"- [{row['system']}] `{row['table']}`：数组表长度变化 `{row['left_len']} -> {row['right_len']}`"
            )
        else:
            lines.append(f"- [{row['system']}] `{row['table']}`：**{row['status']}**")
    if not report["tables"]:
        lines.append("- 已比较的全部配置表与分片合表无记录级内容差异。")
    lines.append("")
    return "\n".join(lines)
