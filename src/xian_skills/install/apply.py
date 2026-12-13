"""Plan, deduplicate, preview, copy, and package Agent Skills safely."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from xian_skills.config.model import (
    home_dir,
    is_reparse_link,
    normalize_path,
    path_contains_reparse,
    user_profile_dir,
)
from xian_skills.errors import XianError
from xian_skills.install.registry import (
    REGISTRY,
    ZipSpec,
    build_legacy_platforms_view,
    get_platform_spec,
)

# Authoritative backward-compatible platform view derived from registry.py
PLATFORMS: dict[str, dict] = build_legacy_platforms_view()

FORBIDDEN_DIR_NAMES = frozenset(
    {
        "__pycache__",
        ".git",
        ".venv",
        "venv",
        ".pytest_cache",
        "data",
        "blobs",
        "captures",
        "backup",
        "dist",
    }
)

FORBIDDEN_FILE_NAMES = frozenset(
    {
        "config.json",
        "install.json",
        "launcher.json",
        "xian-launcher.txt",
        "xian-launcher-posix.txt",
        "xian-python.txt",
        "xian-python-posix.txt",
        "PRIVATE.txt",
        ".env",
    }
)

FORBIDDEN_SUFFIXES = frozenset(
    {
        ".pyc",
        ".pyo",
        ".pyd",
        ".pcap",
        ".pcapng",
        ".jsonl",
        ".apk",
        ".unity3d",
        ".acb",
        ".awb",
        ".usm",
        ".ivf",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".zip",
        ".log",
        ".tmp",
        ".part",
    }
)

ALLOWED_SKILL_SUBDIRS = frozenset({"references", "scripts", "templates", "examples", "assets", "resources"})


def skills_source(explicit: str | Path = "") -> Path:
    if explicit:
        path = normalize_path(explicit) or Path(explicit)
        if not path.is_dir():
            raise XianError(f"技能目录不存在：{path}")
        return path
    candidates: list[Path] = []
    env = os.environ.get("XIAN_ROOT")
    if env:
        norm = normalize_path(env)
        if norm:
            candidates.append(norm)
    candidates.append(Path.cwd())
    candidates.extend(Path.cwd().parents)
    candidates.extend(Path(__file__).resolve().parents)
    seen: set[Path] = set()
    for parent in candidates:
        parent = Path(parent)
        if parent in seen:
            continue
        seen.add(parent)
        candidate = parent / "skills"
        marker = parent / "pyproject.toml"
        if marker.is_file() and candidate.is_dir() and "xian-skills" in marker.read_text(encoding="utf-8"):
            return candidate
    raise XianError("找不到 skills 目录。请在 xian-skills 仓库里运行，或传入 --source。")


def canonical_target_key(raw_path: str | Path) -> tuple[str, Path]:
    """Normalize a target path, resolving existing symlinks/junctions and case on Windows."""
    norm = normalize_path(raw_path) or Path(raw_path)
    abs_path = norm if norm.is_absolute() else (Path.cwd() / norm)

    # Resolve the deepest existing ancestor so junctions/symlinks are collapsed even before leaf creation
    probe = abs_path
    tail_parts: list[str] = []
    while not probe.exists() and probe.parent != probe:
        tail_parts.append(probe.name)
        probe = probe.parent
    try:
        resolved_base = probe.resolve()
    except OSError:
        resolved_base = probe.absolute()

    resolved = resolved_base
    for part in reversed(tail_parts):
        resolved = resolved / part

    clean_str = os.path.normpath(str(resolved)).rstrip("\\/")
    key = os.path.normcase(clean_str)
    return key, Path(clean_str)


def _iter_safe_skill_files(skill_dir: Path) -> list[tuple[Path, str]]:
    """Validate and return (file_path, relative_posix_path) inside a single skill directory."""
    if is_reparse_link(skill_dir):
        raise XianError(f"拒绝打包符号链接或目录联接形式的技能目录：{skill_dir}")
    root_resolved = skill_dir.resolve()
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file() or skill_md.is_symlink():
        raise XianError(f"技能目录缺少合法的 SKILL.md：{skill_dir}")

    collected: list[tuple[Path, str]] = []
    for current_root, dirnames, filenames in os.walk(skill_dir, topdown=True, followlinks=False):
        cur_path = Path(current_root)
        if is_reparse_link(cur_path):
            raise XianError(f"拒绝打包符号链接或目录联接形式的子目录：{cur_path}")

        # Check directory safety and filter forbidden dirs
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = cur_path / dname
            if is_reparse_link(dpath):
                raise XianError(f"拒绝打包符号链接或目录联接：{dpath}")
            if dname in FORBIDDEN_DIR_NAMES or dname.startswith("."):
                continue
            rel_dir = dpath.resolve().relative_to(root_resolved)
            top_part = rel_dir.parts[0]
            if top_part not in ALLOWED_SKILL_SUBDIRS:
                raise XianError(f"拒绝打包未允许的技能子目录：{dpath}")
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = cur_path / fname
            if is_reparse_link(fpath):
                raise XianError(f"拒绝打包符号链接或目录联接：{fpath}")
            if fname in FORBIDDEN_FILE_NAMES or fname.startswith(".env"):
                raise XianError(f"拒绝打包敏感配置文件：{fpath}")
            suffix = fpath.suffix.lower()
            if suffix in FORBIDDEN_SUFFIXES:
                if suffix in {".pyc", ".pyo", ".tmp", ".log"}:
                    continue
                raise XianError(f"拒绝打包受限文件类型（{suffix}）：{fpath}")

            resolved_file = fpath.resolve()
            try:
                rel_posix = resolved_file.relative_to(root_resolved).as_posix()
            except ValueError as exc:
                raise XianError(f"检测到越界文件路径：{fpath}") from exc

            if ".." in rel_posix.split("/") or rel_posix.startswith("/"):
                raise XianError(f"非法的相对归档路径：{rel_posix}")
            collected.append((resolved_file, rel_posix))

    collected.sort(key=lambda pair: pair[1])
    return collected


def list_valid_skills(source: Path) -> list[Path]:
    if not source.is_dir():
        raise XianError(f"技能源目录不存在：{source}")
    if is_reparse_link(source):
        raise XianError(f"技能源目录不能为符号链接或目录联接：{source}")
    skills = []
    for path in sorted(source.iterdir()):
        if not path.is_dir():
            continue
        if is_reparse_link(path):
            if (path / "SKILL.md").is_file():
                raise XianError(f"拒绝使用符号链接或目录联接作为技能目录：{path}")
            continue
        if (path / "SKILL.md").is_file():
            skills.append(path)
    if not skills:
        raise XianError(f"在 {source} 中没有找到包含 SKILL.md 的技能子目录。")
    return skills


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    for file in sorted(item for item in path.rglob("*") if item.is_file() and not item.is_symlink()):
        if "__pycache__" in file.parts or file.suffix.lower() in {".pyc", ".pyo"}:
            continue
        digest.update(file.relative_to(path).as_posix().encode("utf-8"))
        digest.update(file.read_bytes())
    return digest.hexdigest()


def _reject_linked_destination(dest: Path) -> None:
    if is_reparse_link(dest):
        raise XianError(f"拒绝把技能安装到符号链接或目录联接上：{dest}")


def _preview_skill(src: Path, dest: Path, force: bool) -> tuple[str, dict | None]:
    _reject_linked_destination(dest)
    if dest.exists():
        if _digest(src) == _digest(dest):
            return "unchanged", None
        if not force:
            return "would-skip-existing", {"path": str(dest), "skill": src.name, "action": "skip-existing"}
        return "would-overwrite", {"path": str(dest), "skill": src.name, "action": "backup-and-overwrite"}
    return "would-install", None


def _record_backup(backup_root: Path, entry: dict) -> None:
    backup_root.mkdir(parents=True, exist_ok=True)
    manifest = backup_root / "manifest.jsonl"
    with manifest.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _copy_skill(
    src: Path,
    dest: Path,
    *,
    force: bool,
    backup_root: Path,
    platforms: list[str],
    scope: str,
) -> tuple[str, str | None]:
    _reject_linked_destination(dest)
    src_files = _iter_safe_skill_files(src)
    backup_path_str: str | None = None
    if dest.exists():
        old_digest = _digest(dest)
        new_digest = _digest(src)
        if old_digest == new_digest:
            return "unchanged", None
        if not force:
            return "skipped-existing", None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        primary = platforms[0] if platforms else "unknown"
        backup_dir = backup_root / f"{primary}-{scope}-{dest.name}-{stamp}"
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(dest, backup_dir)
        _record_backup(
            backup_root,
            {
                "timestamp": stamp,
                "platforms": platforms,
                "scope": scope,
                "skill": dest.name,
                "original_path": str(dest),
                "backup_path": str(backup_dir),
                "previous_sha256": old_digest,
                "new_sha256": new_digest,
            },
        )
        backup_path_str = str(backup_dir)
        shutil.rmtree(dest)

    dest.mkdir(parents=True, exist_ok=True)
    for abs_file, rel_posix in src_files:
        out_file = dest / Path(rel_posix)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(abs_file, out_file)
    return "installed", backup_path_str


def make_zip(
    source: Path,
    dest: Path,
    *,
    layout: str = "bundle-top-dirs",
    skill_name: str = "",
) -> Path:
    """Create a validated skill ZIP archive supporting bundle and per-skill layouts.

    Supported layouts:
    - 'bundle-top-dirs': All skills in `source`, entries as `<skill>/SKILL.md` (WorkBuddy / legacy Doubao Work).
    - 'bundle-skills-prefix': All skills in `source`, entries as `skills/<skill>/SKILL.md`.
    - 'per-skill-dir': Single skill folder, entries as `<skill>/SKILL.md` (Claude Desktop / Doubao Work single skill).
    - 'per-skill-root': Single skill folder, `SKILL.md` directly at the archive root (`SKILL.md`, `references/...`).
    """
    src_path = Path(source)
    if layout in {"bundle-top-dirs", "bundle-skills-prefix"}:
        skills = list_valid_skills(src_path)
    elif layout in {"per-skill-dir", "per-skill-root"}:
        if skill_name:
            target_skill = src_path / skill_name if (src_path / skill_name).is_dir() else src_path
        elif (src_path / "SKILL.md").is_file():
            target_skill = src_path
        else:
            raise XianError(f"单技能打包需要指向具体技能目录或提供 skill_name：{src_path}")
        if target_skill.name != (skill_name or target_skill.name):
            raise XianError(f"技能目录名与预期不一致：{target_skill}")
        skills = [target_skill]
    else:
        raise XianError(f"未知的 ZIP 打包布局：{layout}")

    archive_entries: list[tuple[Path, str]] = []
    for skill_dir in skills:
        safe_files = _iter_safe_skill_files(skill_dir)
        for abs_file, rel_posix in safe_files:
            if layout == "bundle-top-dirs" or layout == "per-skill-dir":
                arcname = f"{skill_dir.name}/{rel_posix}"
            elif layout == "bundle-skills-prefix":
                arcname = f"skills/{skill_dir.name}/{rel_posix}"
            elif layout == "per-skill-root":
                arcname = rel_posix
            else:
                raise XianError(f"不支持的布局：{layout}")
            if arcname.startswith("/") or ".." in arcname.split("/") or ":" in arcname.split("/")[0]:
                raise XianError(f"拦截不安全的 ZIP 条目名：{arcname}")
            archive_entries.append((abs_file, arcname))

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for abs_file, arcname in archive_entries:
            archive.write(abs_file, arcname)
    return dest_path


def build_platform_zips(
    source: Path,
    dist_root: Path,
    platform_id: str,
    zip_specs: tuple[ZipSpec, ...],
    *,
    dry_run: bool = False,
) -> list[dict]:
    skills = list_valid_skills(source)
    outputs: list[dict] = []
    for zspec in zip_specs:
        if zspec.layout in {"bundle-top-dirs", "bundle-skills-prefix"}:
            fname = zspec.filename or f"xian-skills-{platform_id}.zip"
            out_zip = dist_root / fname
            if not dry_run:
                make_zip(source, out_zip, layout=zspec.layout)
            outputs.append(
                {
                    "platform": platform_id,
                    "scope": "zip",
                    "layout": zspec.layout,
                    "path": str(out_zip),
                    "status": "would-build-zip" if dry_run else "zip-ready",
                    "skill_count": len(skills),
                }
            )
        elif zspec.layout in {"per-skill-dir", "per-skill-root"}:
            sub = zspec.subdir or platform_id
            sub_dir = dist_root / sub
            for skill_dir in skills:
                out_zip = sub_dir / f"{skill_dir.name}.zip"
                if not dry_run:
                    make_zip(skill_dir, out_zip, layout=zspec.layout)
                outputs.append(
                    {
                        "platform": platform_id,
                        "scope": "zip",
                        "layout": zspec.layout,
                        "skill": skill_dir.name,
                        "path": str(out_zip),
                        "status": "would-build-zip" if dry_run else "zip-ready",
                        "skill_count": 1,
                    }
                )
        else:
            raise XianError(f"平台 {platform_id} 配置了未知 ZIP 布局：{zspec.layout}")
    return outputs


def _diagnose_client_multi_dir_duplicates(
    selected_ids: list[str],
    *,
    user_home: Path,
    project: Path | None,
    install_user: bool,
    planned_root_keys: set[str],
    env: dict[str, str] | None = None,
) -> list[dict]:
    """Detect when a single client could see duplicate xian skills across multiple directories (Case 7.B)."""
    warnings: list[dict] = []
    for pid in selected_ids:
        spec = REGISTRY[pid]
        for scope, enabled, base in (
            ("user", install_user, user_home),
            ("project", project is not None, project),
        ):
            if not enabled or base is None or scope not in spec.supported_scopes:
                continue
            candidates = spec.all_candidate_dirs_for_scope(scope, base, env=env)
            active_dirs: list[str] = []
            seen_keys: set[str] = set()
            for cand in candidates:
                ckey, cpath = canonical_target_key(cand)
                if ckey in seen_keys:
                    continue
                seen_keys.add(ckey)
                has_existing_xian = (cpath / "xian" / "SKILL.md").is_file()
                will_write_xian = ckey in planned_root_keys
                if has_existing_xian or will_write_xian:
                    active_dirs.append(str(cpath))
            if len(active_dirs) >= 2:
                warnings.append(
                    {
                        "platform": pid,
                        "scope": scope,
                        "active_skill_roots": active_dirs,
                        "priority_note": spec.priority_note,
                        "migration_hint": (
                            f"{spec.title} 在 {scope} 范围同时检测到多份 xian 技能目录（{', '.join(active_dirs)}）。"
                            "安装器不会擅自删除已有目录；如客户端出现重复同名技能或旧版本遮蔽，请按优先级保留一份并手动移除旧副本。"
                        ),
                    }
                )
    return warnings


def install_skills(
    source: Path,
    home: Path | None = None,
    project: Path | None = None,
    platforms: list[str] | None = None,
    force: bool = False,
    backup_root: Path | None = None,
    install_user: bool = True,
    *,
    dry_run: bool = False,
    dist_root: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict:
    """Execute or preview the 7-stage deduplicated skill installation pipeline."""
    src_dir = Path(source)
    skills = list_valid_skills(src_dir)
    user_home = Path(home) if home is not None else user_profile_dir()
    proj_root = Path(project) if project is not None else None
    app_home = home_dir()
    bkp_root = Path(backup_root) if backup_root is not None else (app_home / "backup")
    dst_root = Path(dist_root) if dist_root is not None else (
        bkp_root.parent / "dist" if backup_root is not None else (app_home / "dist")
    )

    if platforms is None:
        raise XianError("请提供目标平台列表，或通过 parse_platform_selection 解析平台。")

    # 1. Resolve target platforms (supports aliases, preserves order, deduplicates IDs)
    resolved_ids: list[str] = []
    seen_ids: set[str] = set()
    for raw_name in platforms:
        spec = get_platform_spec(raw_name)
        if spec.id not in seen_ids:
            seen_ids.add(spec.id)
            resolved_ids.append(spec.id)

    # 2 & 3 & 4. Build installation plan, normalize paths, and merge identical physical targets
    physical_ops: dict[str, dict] = {}
    logical_requests: list[dict] = []
    planned_root_keys: set[str] = set()
    skipped_scopes: list[dict] = []
    manual_steps: list[dict] = []
    limitations: list[dict] = []

    for pid in resolved_ids:
        spec = REGISTRY[pid]
        if spec.manual_import_note:
            manual_steps.append({"platform": pid, "instruction": spec.manual_import_note})
        if "partial" in spec.integration_modes or spec.local_exec != "yes":
            limitations.append(
                {
                    "platform": pid,
                    "local_exec": spec.local_exec,
                    "applicable_clients": spec.applicable_clients,
                    "note": spec.note,
                }
            )

        for scope in ("user", "project"):
            if scope == "user" and not install_user:
                continue
            if scope == "project" and proj_root is None:
                continue

            target_roots = (
                spec.resolve_user_targets(user_home, env=env)
                if scope == "user"
                else spec.resolve_project_targets(proj_root)
            )
            if not target_roots:
                skipped_scopes.append(
                    {
                        "platform": pid,
                        "scope": scope,
                        "reason": f"{spec.title} 在 {scope} 范围无自动发现目录，请使用对应的 ZIP 导入或 MCP 方式。",
                    }
                )
                continue

            for root_dir in target_roots:
                if path_contains_reparse(root_dir):
                    raise XianError(f"拒绝安装到包含符号链接或目录联接的路径：{root_dir}")
                rkey, _ = canonical_target_key(root_dir)
                planned_root_keys.add(rkey)
                for skill_dir in skills:
                    raw_dest = root_dir / skill_dir.name
                    if path_contains_reparse(raw_dest):
                        raise XianError(f"拒绝安装到符号链接或目录联接：{raw_dest}")
                    ckey, norm_dest = canonical_target_key(raw_dest)
                    logical_requests.append(
                        {
                            "platform": pid,
                            "scope": scope,
                            "skill": skill_dir.name,
                            "logical_path": str(raw_dest),
                            "canonical_key": ckey,
                            "physical_path": str(norm_dest),
                        }
                    )
                    op = physical_ops.get(ckey)
                    if op is None:
                        physical_ops[ckey] = {
                            "canonical_key": ckey,
                            "src": skill_dir,
                            "dest": norm_dest,
                            "skill": skill_dir.name,
                            "scope": scope,
                            "platforms": [pid],
                        }
                    else:
                        if pid not in op["platforms"]:
                            op["platforms"].append(pid)

    # 5. Check multi-directory duplicate hazards for each selected client
    duplicate_warnings = _diagnose_client_multi_dir_duplicates(
        resolved_ids,
        user_home=user_home,
        project=proj_root,
        install_user=install_user,
        planned_root_keys=planned_root_keys,
        env=env,
    )

    # 6. Execute (or preview in dry-run) each unique physical target ONCE
    conflicts: list[dict] = []
    op_outcomes: dict[str, dict] = {}
    deduplicated_targets: list[dict] = []

    for ckey, op in physical_ops.items():
        if len(op["platforms"]) > 1:
            deduplicated_targets.append(
                {
                    "path": str(op["dest"]),
                    "platforms": list(op["platforms"]),
                    "scope": op["scope"],
                }
            )
        if dry_run:
            status, conflict = _preview_skill(op["src"], op["dest"], force=force)
            if conflict is not None:
                conflict["platforms"] = list(op["platforms"])
                conflicts.append(conflict)
            op_outcomes[ckey] = {"status": status, "backup_path": None}
        else:
            status, bkp_path = _copy_skill(
                op["src"],
                op["dest"],
                force=force,
                backup_root=bkp_root,
                platforms=op["platforms"],
                scope=op["scope"],
            )
            if status == "skipped-existing":
                conflicts.append(
                    {
                        "path": str(op["dest"]),
                        "skill": op["skill"],
                        "platforms": list(op["platforms"]),
                        "action": "skipped-existing",
                    }
                )
            op_outcomes[ckey] = {"status": status, "backup_path": bkp_path}

    # 7. Assemble per-platform results & build/preview ZIP packages
    results: list[dict] = []
    for req in logical_requests:
        ckey = req["canonical_key"]
        op = physical_ops[ckey]
        outcome = op_outcomes[ckey]
        shared_peers = [p for p in op["platforms"] if p != req["platform"]]
        row = {
            "platform": req["platform"],
            "scope": req["scope"],
            "path": req["logical_path"],
            "status": outcome["status"],
            "shared_target": len(op["platforms"]) > 1,
        }
        if shared_peers:
            row["shared_with"] = shared_peers
        if outcome["backup_path"]:
            row["backup_path"] = outcome["backup_path"]
        results.append(row)

    zip_outputs: list[dict] = []
    for pid in resolved_ids:
        spec = REGISTRY[pid]
        if spec.zip_layouts:
            built = build_platform_zips(
                src_dir,
                dst_root,
                pid,
                spec.zip_layouts,
                dry_run=dry_run,
            )
            zip_outputs.extend(built)
            for zrow in built:
                results.append(
                    {
                        "platform": zrow["platform"],
                        "scope": "zip",
                        "path": zrow["path"],
                        "status": zrow["status"],
                        "layout": zrow["layout"],
                    }
                )

    active_scopes = []
    if install_user:
        active_scopes.append("user")
    if proj_root is not None:
        active_scopes.append("project")
    if zip_outputs:
        active_scopes.append("zip")

    return {
        "dry_run": dry_run,
        "selected_platforms": resolved_ids,
        "scopes": active_scopes,
        "logical_target_count": len(logical_requests),
        "physical_write_count": len(physical_ops),
        "deduplicated_targets": deduplicated_targets,
        "zips": zip_outputs,
        "conflicts": conflicts,
        "duplicate_warnings": duplicate_warnings,
        "skipped_scopes": skipped_scopes,
        "manual_steps": manual_steps,
        "limitations": limitations,
        "results": results,
        "invocation_verified": False,
    }


def format_install_report(payload: dict) -> str:
    mode_tag = "[预览模式 --dry-run，未写入任何文件]" if payload.get("dry_run") else "[安装完成]"
    if not payload.get("dry_run") and payload.get("conflicts"):
        mode_tag = "[部分技能未更新，保留本地副本]"
    platforms = ", ".join(payload.get("selected_platforms") or []) or "(无)"
    scopes = ", ".join(payload.get("scopes") or []) or "(无)"
    lines = [
        f"{mode_tag} 选中平台: {platforms}",
        f"安装范围: {scopes} | 逻辑技能目标: {payload.get('logical_target_count', 0)} | 物理去重后目标: {payload.get('physical_write_count', 0)}",
    ]

    if payload.get("selection_note"):
        lines.append(f"默认策略说明: {payload['selection_note']}")

    status_counts: dict[str, int] = {}
    for row in payload.get("results") or []:
        st = row.get("status", "unknown")
        status_counts[st] = status_counts.get(st, 0) + 1
    if status_counts:
        summary = ", ".join(f"{k}={v}" for k, v in sorted(status_counts.items()))
        lines.append(f"结果统计: {summary} | invocation_verified=false")

    dedup = payload.get("deduplicated_targets") or []
    if dedup:
        lines.append(f"共享物理路径合并去重: 共合并 {len(dedup)} 个技能目录（如 {dedup[0]['path']} <- {', '.join(dedup[0]['platforms'])}）")

    zips = payload.get("zips") or []
    if zips:
        lines.append("生成的上传包 (ZIP):")
        shown = 0
        for z in zips:
            if shown < 6:
                lines.append(f"  - [{z['platform']}] ({z['layout']}) {z['path']} [{z['status']}]")
                shown += 1
        if len(zips) > shown:
            lines.append(f"  ... 其余 {len(zips) - shown} 个单技能 ZIP 位于同级目录")

    conflicts = payload.get("conflicts") or []
    if conflicts:
        lines.append("同名冲突处理:")
        for c in conflicts[:10]:
            lines.append(f"  - {c['path']} -> {c['action']}")
        lines.append("核对差异后再用 --force 备份并更新。使用 install.ps1 时对应 -Force。")

    dup_warns = payload.get("duplicate_warnings") or []
    if dup_warns:
        lines.append("多目录同名副本提醒:")
        for w in dup_warns:
            lines.append(f"  - [{w['platform']}/{w['scope']}] {w['migration_hint']}")

    manuals = payload.get("manual_steps") or []
    if manuals:
        lines.append("客户端手动导入或激活提示:")
        for m in manuals:
            lines.append(f"  - [{m['platform']}] {m['instruction']}")

    limits = payload.get("limitations") or []
    if limits:
        lines.append("兼容性与本地执行边界:")
        for lim in limits:
            lines.append(f"  - [{lim['platform']}] ({lim['local_exec']}) {lim['applicable_clients']}")

    return "\n".join(lines)


def write_receipt(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
