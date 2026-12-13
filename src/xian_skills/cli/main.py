"""Unified CLI. Skills tell an agent which command to run; this module does the work."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from xian_skills.config.model import home_dir, load_config, normalize_path, save_config, user_profile_dir
from xian_skills.errors import EnvError, NeedConfirm, XianError
from xian_skills.version import __version__


def _p(raw: str | Path) -> Path:
    return normalize_path(raw) or Path(raw)


def _print(payload, as_json: bool, text: str | None = None) -> None:
    if as_json or text is None:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(text)


def _cfg(args):
    path = _p(args.config) if getattr(args, "config", "") else None
    return load_config(path)


def _warehouse(cfg):
    from xian_skills.storage.warehouse import Warehouse

    warehouse = Warehouse(cfg.data_dir)
    warehouse.ensure()
    return warehouse


def _adb(cfg, device: str = "", replace: bool = False):
    from xian_skills.device.adb import Adb
    from xian_skills.device.emulators.models import normalize_adb_serial
    from xian_skills.device.emulators.registry import resolve_emulator_filter
    from xian_skills.device.select import select_adb

    raw_serial = device or cfg.data.get("device") or ""
    requested_serial = normalize_adb_serial(raw_serial) if raw_serial else ""
    emu_type = cfg.data.get("emulator_type") or "auto"
    emu_path = cfg.data.get("emulator_path") or ""
    emu_inst = cfg.data.get("emulator_instance") or ""

    report = select_adb(
        cfg.data.get("adb_path") or "",
        auto_connect=bool(cfg.data.get("auto_connect", True)),
        replace=replace,
        emulator_type=emu_type,
        emulator_path=emu_path,
        emulator_instance=emu_inst,
        target_device=requested_serial,
    )
    exe = report.get("adb")
    if not exe:
        raise EnvError(
            "没有找到可用的 adb。请安装 Android SDK Platform-Tools，或通过 xian init --adb <路径> 指定模拟器自带 adb.exe。",
            payload=report,
        )
    if report.get("adb") and not cfg.data.get("adb_path"):
        cfg.data["adb_path"] = exe
        save_config(cfg)

    online = report.get("online") or []
    raw_online = report.get("raw_online") or online
    online_details = report.get("online_details") or []
    offline = report.get("offline") or []
    unauthorized = report.get("unauthorized") or []
    paired_aliases = report.get("paired_aliases") or {}

    if requested_serial:
        if requested_serial in unauthorized:
            raise EnvError(report.get("diagnosis") or f"设备 {requested_serial} 处于 unauthorized（未授权调试）。", payload=report)
        if requested_serial in offline:
            paired = paired_aliases.get(requested_serial)
            if paired and paired in raw_online:
                requested_serial = paired
            else:
                raise EnvError(report.get("diagnosis") or f"设备 {requested_serial} 处于 offline。", payload=report)
        elif requested_serial not in raw_online:
            raise EnvError(
                report.get("diagnosis")
                or f"指定的设备 {requested_serial} 当前未在线。请确认模拟器已启动并开启 ADB 调试。",
                payload=report,
            )
        return Adb(exe, requested_serial)

    # Filter online candidates if user configured emulator_type or emulator_instance
    candidates_online = list(online_details) if online_details else [{"serial": s} for s in online]
    allowed_types = resolve_emulator_filter(emu_type)
    wanted_inst = emu_inst.strip().lower()
    if allowed_types is not None:
        candidates_online = [d for d in candidates_online if d.get("emulator_type") in allowed_types]
    if wanted_inst:
        candidates_online = [
            d
            for d in candidates_online
            if (d.get("instance_name") or "").lower() == wanted_inst
            or (d.get("display_name") or "").lower() == wanted_inst
        ]

    if len(candidates_online) == 1:
        return Adb(exe, candidates_online[0]["serial"])

    if not candidates_online:
        if online and (allowed_types is not None or wanted_inst):
            avail_desc = ", ".join(
                f"{d.get('serial')} ({d.get('emulator_type') or 'generic'}/{d.get('instance_name') or '-'})"
                for d in online_details
            ) or ", ".join(online)
            raise EnvError(
                f"当前没有匹配配置（emulator_type={emu_type}, instance={emu_inst or '*'}）的在线设备。当前在线：{avail_desc}",
                payload=report,
            )
        raise EnvError(
            report.get("diagnosis")
            or "没有在线设备。请先启动模拟器并在设置中开启 ADB 调试，或用 --device <序列号> 指定。",
            payload=report,
        )

    # Multiple distinct online devices: never favor MuMu or silently pick index 0; exit code 4
    summary_items = []
    for item in candidates_online:
        brand = item.get("brand") or item.get("emulator_type") or "标准 ADB 设备"
        inst = item.get("display_name") or item.get("instance_name") or ""
        inst_part = f" / 实例:{inst}" if inst else ""
        summary_items.append(f"{item['serial']} [{brand}{inst_part}]")
    serial_list = [item["serial"] for item in candidates_online]
    raise NeedConfirm(
        f"检测到多台在线设备（{'; '.join(summary_items)}），为避免连错实例，请用 --device <序列号> 明确指定目标设备。",
        payload={
            "devices": serial_list,
            "device_details": candidates_online,
        },
    )


def _clients(cfg, adb):
    from xian_skills.client.sync import discover_client

    return discover_client(adb, cfg.data.get("channels") or {})


def _write_launcher() -> dict:
    from xian_skills.install.launcher import write_launchers

    return write_launchers(home_dir())


def cmd_tools_decompiler(args):
    from xian_skills.tools.decompiler import install, status

    cfg = _cfg(args)
    payload = install(cfg, yes=args.yes) if args.install else status(cfg.data.get("decompiler_path") or "")
    _print(payload, args.json)
    return 0


def cmd_doctor(args):
    from xian_skills.environment.doctor import doctor, format_doctor

    report = doctor(_cfg(args), probe_devices=not args.no_device)
    _print(report, args.json, format_doctor(report))
    return 0 if report["python"]["ok"] else 2


def cmd_init(args):
    from xian_skills.device.emulators.models import normalize_adb_serial
    from xian_skills.device.emulators.registry import resolve_emulator_filter

    cfg = _cfg(args)
    if args.data_dir:
        cfg.data["data_dir"] = args.data_dir
    if args.adb:
        cfg.data["adb_path"] = args.adb
    if args.device:
        cfg.data["device"] = normalize_adb_serial(args.device)
    if getattr(args, "emulator_type", ""):
        resolve_emulator_filter(args.emulator_type)
        cfg.data["emulator_type"] = args.emulator_type.strip().lower()
    if getattr(args, "emulator_path", ""):
        cfg.data["emulator_path"] = args.emulator_path
    if getattr(args, "emulator_instance", ""):
        cfg.data["emulator_instance"] = args.emulator_instance.strip()
    if getattr(args, "decompiler", ""):
        cfg.data["decompiler_path"] = args.decompiler
    if getattr(args, "vgmstream", ""):
        cfg.data["vgmstream_path"] = args.vgmstream
    if getattr(args, "ffmpeg", ""):
        cfg.data["ffmpeg_path"] = args.ffmpeg
    save_config(cfg)
    _write_launcher()
    warehouse = _warehouse(cfg)
    deps = None
    if args.yes:
        if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
            raise XianError("当前不是虚拟环境。请用 installers/windows/install.ps1 创建 .venv，再安装依赖。", code=2)
        import subprocess

        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "msgpack", "pycryptodome", "UnityPy"],
            capture_output=True,
            text=True,
            errors="replace",
        )
        deps = {"code": proc.returncode, "tail": (proc.stdout or proc.stderr or "")[-500:]}
        if proc.returncode != 0:
            raise XianError("依赖安装失败", code=3, payload=deps)
    payload = {"config": str(cfg.path), "data_dir": str(warehouse.root), "deps": deps}
    _print(payload, args.json)
    return 0


def cmd_status(args):
    from xian_skills.diagnostics.status import build_status, format_status
    from xian_skills.environment.doctor import doctor

    cfg = _cfg(args)
    report = doctor(cfg, probe_devices=not args.no_device)
    clients = []
    if report.get("online_devices") and not args.no_device:
        try:
            serial = args.device or cfg.data.get("device") or (report["online_devices"][0] if len(report["online_devices"]) == 1 else "")
            if serial:
                from xian_skills.device.adb import Adb

                clients = _clients(cfg, Adb(report["adb"]["selected"], serial)).get("clients") or []
        except XianError:
            clients = []
    warehouse = _warehouse(cfg)
    status = build_status(report, cfg.data_dir, clients)
    from xian_skills.diagnostics.status import gate_states

    decompiler_ok = bool((report.get("decompiler") or {}).get("verified_hash") or (report.get("decompiler") or {}).get("usable"))
    has_snapshot = any(
        snap.get("complete")
        for channel in ("official", "zhengdao")
        for snap in warehouse.list_snapshots(channel)
    )
    status["features"] = gate_states(status["features"], decompiler_ok=decompiler_ok, has_snapshot=has_snapshot)
    from xian_skills.storage.warehouse import latest_complete

    extracted = []
    for channel in ("official", "zhengdao"):
        latest = latest_complete(warehouse, channel)
        snaps = warehouse.list_snapshots(channel)
        extracted.append(
            {
                "channel": channel,
                "snapshots": len(snaps),
                "complete_count": sum(1 for snap in snaps if snap.get("complete")),
                "latest_complete": None
                if latest is None
                else {"id": latest["id"], "version": latest.get("version"), "files": len(latest.get("files") or [])},
            }
        )
    data_path = Path(cfg.data_dir).resolve()
    status["warehouse"] = {
        "data_dir": str(data_path),
        "user_store": str(home_dir() / "data"),
        "inside_project_tree": "xian-skills" in data_path.parts,
        "channels": extracted,
    }
    missing_ffmpeg = not any(row["name"] == "ffmpeg" and row["ok"] for row in report.get("external_tools") or [])
    status["needs_authorization"] = [
        "抓包会执行 adb root 并启动 tcpdump，必须单独同意。",
        "运行时探测会附加进程，必须单独同意。",
    ]
    if missing_ffmpeg:
        status["needs_authorization"].append("本机没有 ffmpeg。把 IVF 转成 mp4 需要先安装它，安装前要确认来源。")
    _print(status, args.json, format_status(status))
    return 0


def cmd_verify(args):
    from xian_skills.diagnostics.status import save_cap
    from xian_skills.diagnostics.verify import record_suite, run_suite

    cfg = _cfg(args)
    _warehouse(cfg)
    result = record_suite(cfg.data_dir, run_suite())
    exit_code = 0 if result["ok"] else 1
    device = None
    if args.device_check:
        try:
            adb = _adb(cfg, args.device)
            found = _clients(cfg, adb)
            device = found
            verified = []
            for client in found.get("clients") or []:
                if client.get("installed") and (client.get("version") or {}).get("current"):
                    verified.append(f"{client['channel']} {client['version']['current']}")
            if verified:
                save_cap(cfg.data_dir, "client_version", "verified", "; ".join(verified) + f" on {adb.serial}")
            else:
                exit_code = 2
                installed = [row["channel"] for row in (found.get("clients") or []) if row.get("installed")]
                if installed:
                    result["device_note"] = "客户端已安装，但没有读到 version.txt。"
                    save_cap(cfg.data_dir, "client_version", "failed", result["device_note"])
                else:
                    result["device_note"] = "设备在线，但没有安装已配置的游戏包。"
                    save_cap(cfg.data_dir, "client_version", "ready", result["device_note"])
        except XianError as exc:
            exit_code = exc.code
            device = {"error": str(exc)}
            if isinstance(exc, NeedConfirm):
                result["confirm"] = True
            else:
                save_cap(cfg.data_dir, "client_version", "failed", str(exc))
    result["ok"] = exit_code == 0
    result["device"] = device
    _print(result, args.json)
    return exit_code


def cmd_client_discover(args):
    cfg = _cfg(args)
    adb = _adb(cfg, args.device)
    payload = _clients(cfg, adb)
    _print(payload, args.json)
    return 0


def cmd_client_import(args):
    from xian_skills.client.sync import import_directory

    cfg = _cfg(args)
    apk_arg = _p(args.apk) if getattr(args, "apk", "") else None
    payload = import_directory(_warehouse(cfg), args.channel, args.version, _p(args.src), apk=apk_arg)
    _print(payload, args.json)
    return 0


def cmd_client_sync(args):
    if not args.yes:
        raise NeedConfirm(f"将把 {args.channel} 客户端文件复制到本地数据目录并保存新快照。确认后加 --yes。")
    from xian_skills.client.sync import sync_device

    cfg = _cfg(args)
    adb = _adb(cfg, args.device)
    include = [item for item in (args.include or "").split(",") if item]
    payload = sync_device(
        adb,
        _warehouse(cfg),
        args.channel,
        cfg.package(args.channel),
        yes=args.yes,
        include=include or None,
    )
    _print(payload, args.json)
    return 0


def cmd_client_snapshots(args):
    cfg = _cfg(args)
    payload = {"channel": args.channel, "snapshots": _warehouse(cfg).list_snapshots(args.channel)}
    _print(payload, args.json)
    return 0


def cmd_client_inspect(args):
    from xian_skills.client.sync import inspect_snapshot_completeness
    from xian_skills.storage.warehouse import latest_complete

    cfg = _cfg(args)
    warehouse = _warehouse(cfg)
    snap_id = getattr(args, "snapshot", "latest") or "latest"
    if snap_id == "latest":
        manifest = latest_complete(warehouse, args.channel) or warehouse.latest_snapshot(args.channel)
        if manifest is None:
            raise XianError(f"渠道 {args.channel} 尚无任何本地快照。", code=2)
    else:
        manifest = warehouse.read_snapshot(args.channel, snap_id)
    report = inspect_snapshot_completeness(manifest)
    payload = {
        "channel": args.channel,
        "id": manifest.get("id"),
        "version": manifest.get("version"),
        "collected_at": manifest.get("collected_at"),
        "source": manifest.get("source"),
        "source_summary": manifest.get("source_summary"),
        **report,
    }
    _print(payload, args.json)
    return 0


def cmd_client_diff(args):
    from xian_skills.storage.warehouse import diff_manifests

    cfg = _cfg(args)
    warehouse = _warehouse(cfg)
    left = warehouse.read_snapshot(args.channel, args.left)
    right = warehouse.read_snapshot(args.channel, args.right)
    _print(diff_manifests(left, right), args.json)
    return 0


def cmd_client_materialize(args):
    cfg = _cfg(args)
    dest = _warehouse(cfg).export_snapshot(args.channel, args.snapshot, Path(args.dest))
    _print({"dest": str(dest)}, args.json)
    return 0


def cmd_lua_decode(args):
    from xian_skills.lua.decrypt import decode_raw, decode_tree

    inp = _p(args.input)
    out_path = _p(args.output)
    if args.raw:
        data = inp.read_bytes()
        out = decode_raw(data)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(out)
        payload = {"output": str(out_path), "lj": out.startswith(b"\x1bLJ"), "size": len(out)}
    else:
        payload = decode_tree(inp, out_path, tag=args.tag, limit=args.limit)
    _print(payload, args.json)
    return 0


def cmd_lua_decompile(args):
    from xian_skills.lua.decompile import decompile_tree
    from xian_skills.tools.decompiler import resolve_decompiler

    cfg = _cfg(args)
    wh = _warehouse(cfg)
    decompiler = resolve_decompiler(cfg.data.get("decompiler_path") or "") or Path(cfg.data.get("decompiler_path") or "")
    payload = decompile_tree(
        _p(args.input),
        _p(args.output),
        decompiler,
        limit=args.limit,
        workers=getattr(args, "workers", 0) or 0,
        match_regex=getattr(args, "match", "") or "",
        shared_cache_dir=wh.root / "cache" / "lua_decompile",
    )
    _print(payload, args.json)
    return 0 if payload["fail"] == 0 else 3


def cmd_lua_tables(args):
    from xian_skills.lua.pipeline import export_tree

    cfg = _cfg(args)
    wh = _warehouse(cfg)
    payload = export_tree(
        _p(args.input),
        _p(args.output),
        include_non_config=bool(getattr(args, "include_non_config", False)),
        workers=getattr(args, "workers", 0) or 0,
        shared_cache_dir=wh.root / "cache" / "lua_tables",
    )
    _print(payload, args.json)
    return 0 if payload["fail"] == 0 else 3


def cmd_lua_constants(args):
    from xian_skills.lua.pipeline import dump_constants

    payload = dump_constants(_p(args.input))
    if args.output:
        out_path = _p(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if payload.get("mode") == "directory":
        summary = {
            "mode": "directory",
            "ok": payload.get("ok", 0),
            "plain_skipped": payload.get("plain_skipped", 0),
            "fail": payload.get("fail", 0),
            "total_strings": payload.get("total_strings", 0),
            "output": args.output,
        }
    else:
        summary = {"strings": len(payload.get("strings") or []), "output": args.output, "error": payload.get("error")}
    _print(summary, args.json)
    return 0


def cmd_lua_index(args):
    from xian_skills.lua.pipeline import build_index

    payload = build_index(
        _p(args.lua) if args.lua else None,
        _p(args.tables) if args.tables else None,
        _p(args.output),
        constants_root=_p(args.constants) if getattr(args, "constants", "") else None,
    )
    _print(payload, args.json)
    return 0


def cmd_lua_build(args):
    from xian_skills.lua.workspace import build_lua_workspace
    from xian_skills.tools.decompiler import resolve_decompiler

    cfg = _cfg(args)
    wh = _warehouse(cfg)
    decompiler = resolve_decompiler(cfg.data.get("decompiler_path") or "") or Path(cfg.data.get("decompiler_path") or "")
    payload = build_lua_workspace(
        warehouse=wh,
        channel=args.channel,
        snapshot=args.snapshot,
        src=_p(args.src) if args.src else None,
        apk=_p(args.apk) if args.apk else None,
        version=args.version,
        output=_p(args.output) if args.output else None,
        decompiler=decompiler,
        workers=args.workers,
        include_constants=bool(args.with_constants),
    )
    _print(payload, args.json)
    return 0 if payload.get("ok") else 3


def cmd_query(args):
    from xian_skills.query.ask import ask, build_catalog, format_link_report, link_id, load_catalog
    from xian_skills.query.engine import query_index, query_table

    provenance = {"channel": args.channel, "version": args.version, "snapshot": args.snapshot}
    text_out = None
    if args.catalog and not args.build_catalog and (args.q or args.link):
        cat = load_catalog(_p(args.catalog))
        for key, value in provenance.items():
            if value and cat.get(key) and value != cat[key]:
                raise XianError(f"{key}={value} 与索引中的 {cat[key]} 冲突，不能覆盖索引来源。")
    if args.build_catalog:
        if not args.output:
            raise XianError("构建目录索引需要 --output 指定输出目录")
        payload = build_catalog(_p(args.build_catalog), _p(args.output), provenance)
    elif args.catalog and args.q and not args.link:
        payload = ask(cat, args.q, limit=args.limit)
    elif args.link and (args.tables_dir or args.catalog):
        tables_dir = _p(args.tables_dir) if args.tables_dir else None
        if tables_dir is None and args.catalog:
            if not cat.get("tables_dir"):
                raise XianError("目录索引中缺少 tables_dir，请传入 --tables-dir")
            tables_dir = _p(cat["tables_dir"])
            provenance = {
                "channel": args.channel or cat.get("channel"),
                "version": args.version or cat.get("version"),
                "snapshot": args.snapshot or cat.get("snapshot"),
            }
        payload = link_id(
            tables_dir,
            args.link,
            provenance,
            limit=args.limit,
            mode=args.link_mode,
            max_depth=args.max_depth,
        )
        text_out = format_link_report(payload)
    elif args.table:
        payload = query_table(_p(args.table), args.field or None, args.op or None, args.value or None, limit=args.limit)
        payload.update({key: value for key, value in provenance.items() if value})
    elif args.index and args.q:
        payload = query_index(_p(args.index), args.kind, args.q, limit=args.limit)
        payload.update({key: value for key, value in provenance.items() if value})
    else:
        raise XianError("查询需要 --table、--catalog 加 --q、--index 加 --q，或 --link 加 --tables-dir/--catalog")
    _print(payload, args.json, text_out)
    return 0


def cmd_lua_bc_grep(args):
    from xian_skills.lua.probes import bytecode_grep

    payload = bytecode_grep(
        _p(args.root),
        args.q,
        regex=bool(args.regex),
        case_sensitive=bool(args.case_sensitive),
        limit=args.limit,
    )
    _print(payload, args.json)
    return 0


def cmd_lua_extract_fn(args):
    from xian_skills.lua.probes import extract_functions

    names = [x.strip() for x in (args.func or "").split(",") if x.strip()] or None
    line_range = None
    if getattr(args, "lines", ""):
        parts = args.lines.split(":")
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            raise XianError("--lines 格式应为 start:end（例如 1400:1480）")
        line_range = (int(parts[0]), int(parts[1]))
    payload = extract_functions(_p(args.file), names=names, line_range=line_range)
    text_out = None
    if not args.json:
        if payload.get("mode") == "line_range":
            text_out = payload.get("code")
        elif payload.get("mode") == "extract_functions":
            blocks = [f"-- {f['name']} ({f['start_line']}:{f['end_line']})\n{f['code']}" for f in payload.get("functions") or []]
            text_out = "\n\n".join(blocks) if blocks else f"未找到匹配函数：{args.func}"
    if getattr(args, "output", ""):
        out_p = _p(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(text_out or json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload["output"] = str(out_p)
    _print(payload, args.json, text_out)
    return 0


def cmd_search(args):
    from xian_skills.query.engine import search_text

    payload = search_text(
        _p(args.root),
        args.q,
        limit=args.limit,
        regex=bool(getattr(args, "regex", False)),
        context=getattr(args, "context", 0) or 0,
    )
    _print(payload, args.json)
    return 0


def cmd_capture_start(args):
    from xian_skills.capture.session import Session, request_start

    request_start(args.yes)
    cfg = _cfg(args)
    warehouse = _warehouse(cfg)
    adb = _adb(cfg, args.device)
    out = Path(args.out) if args.out else warehouse.root / "captures" / args.session
    payload = Session(adb, out, args.session, profile=args.profile, rotate_mb=args.rotate_mb).run(minutes=args.minutes)
    _print(payload, args.json)
    return 0


def cmd_capture_stop(args):
    from xian_skills.capture.session import stop_session

    cfg = _cfg(args)
    if args.out:
        out = Path(args.out)
    elif args.session:
        out = _warehouse(cfg).root / "captures" / args.session
    else:
        lock = _warehouse(cfg).root / "captures" / "LOCK"
        if not lock.is_file():
            raise XianError("没有正在进行的抓包。请传入 --out 或 --session。")
        out = Path(json.loads(lock.read_text(encoding="utf-8"))["out"])
    adb = None
    try:
        adb = _adb(cfg, args.device)
    except XianError:
        adb = None
    _print(stop_session(out, adb), args.json)
    return 0


def cmd_capture_status(args):
    from xian_skills.capture.session import status

    cfg = _cfg(args)
    lock = _warehouse(cfg).root / "captures" / "LOCK"
    _print(status(lock), args.json)
    return 0


def cmd_capture_parse(args):
    from xian_skills.capture.session import parse_capture

    payload = parse_capture(Path(args.pcap), Path(args.output), profile=args.profile)
    _print(payload, args.json)
    return 0


def cmd_capture_stats(args):
    from xian_skills.capture.session import stats

    _print(stats(Path(args.jsonl)), args.json)
    return 0


def cmd_capture_battles(args):
    from xian_skills.capture.battles import extract_combat_battles

    payload = extract_combat_battles(
        _p(args.jsonl),
        include_raw_ids=bool(getattr(args, "no_redact", False)),
    )
    if getattr(args, "output", ""):
        out_p = _p(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload["output"] = str(out_p)
    _print(payload, args.json)
    return 0


def cmd_assets(args):
    from xian_skills.assets.export import export_path

    cfg = _cfg(args)
    payload = export_path(
        _p(args.input),
        _p(args.output),
        kind=args.kind,
        vgmstream=cfg.data.get("vgmstream_path") or "",
        ffmpeg=cfg.data.get("ffmpeg_path") or "",
        limit=args.limit,
        dedupe_identical=bool(getattr(args, "dedupe_identical", False)),
    )
    _print(payload, args.json)
    return 0


def cmd_assets_locate(args):
    from xian_skills.assets.export import export_path
    from xian_skills.assets.manifest import locate_assets

    cfg = _cfg(args)
    wh = _warehouse(cfg)
    payload = locate_assets(
        args.q,
        manifest_path=_p(args.manifest) if args.manifest else None,
        bundle_dir=_p(args.bundle_dir) if args.bundle_dir else None,
        warehouse=wh,
        channel=args.channel,
        snapshot=args.snapshot,
        regex=bool(args.regex),
        limit=args.limit,
    )
    if getattr(args, "export", ""):
        out_dir = _p(args.export)
        exported_bundles = []
        seen_bpaths: set[str] = set()
        for hit in payload.get("hits") or []:
            bpath = hit.get("local_bundle_path")
            if bpath and bpath not in seen_bpaths and Path(bpath).is_file():
                seen_bpaths.add(bpath)
                res = export_path(
                    Path(bpath),
                    out_dir,
                    kind=args.kind,
                    vgmstream=cfg.data.get("vgmstream_path") or "",
                    ffmpeg=cfg.data.get("ffmpeg_path") or "",
                )
                exported_bundles.append({"bundle": hit.get("bundle_name"), "saved": len(res.get("saved") or []), "errors": len(res.get("errors") or [])})
        payload["exported"] = {"output_dir": str(out_dir), "bundles_processed": len(exported_bundles), "details": exported_bundles}
    _print(payload, args.json)
    return 0


def cmd_research_mijing(args):
    from xian_skills.research.mijing import DEFAULT_SKIP_SKILLS, format_mijing_markdown, summarize_jsonl

    cfg = _cfg(args)
    wh = _warehouse(cfg)
    skip_skills = set(DEFAULT_SKIP_SKILLS)
    if getattr(args, "skip_skills", ""):
        skip_skills = {int(x.strip()) for x in args.skip_skills.split(",") if x.strip()}
    report = summarize_jsonl(
        _p(args.jsonl),
        me=args.me or None,
        skills_source=_p(args.tables) if getattr(args, "tables", "") else None,
        warehouse_root=wh.root,
        channel=getattr(args, "channel", "official") or "official",
        skip_skills=skip_skills,
        redact_player=not bool(getattr(args, "no_redact", False)),
        strict_scene=True,
        min_hits=getattr(args, "min_hits", 3),
    )
    md = format_mijing_markdown(report)
    if getattr(args, "output", ""):
        out_p = _p(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        if out_p.suffix.lower() == ".json":
            out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            out_p.write_text(md, encoding="utf-8")
        report["output"] = str(out_p)
    _print(report, args.json, None if args.json else md)
    return 0


def cmd_research_training(args):
    from xian_skills.research.training import compare_training, format_training

    result = compare_training(_p(args.tables), args.skill_id, args.from_level, args.to_level)
    _print(result, args.json, format_training(result))
    return 0


def cmd_research_pvp(args):
    from xian_skills.research.pvp import coefs_from_table, evaluate, load_coef_note

    values = {
        "hitrate": args.hitrate,
        "dodge": args.dodge,
        "crit": args.crit,
        "crit_resist": args.crit_resist,
        "my_dim": args.my_dim,
        "op_dim": args.op_dim,
        "my_ex": args.my_ex,
        "op_ex": args.op_ex,
        "crit_damage": args.crit_damage,
        "op_crit_defense": args.op_crit_defense,
        "user_rank": args.user_rank or None,
        "skill_rank": args.skill_rank,
        "as_base": args.as_base,
        "as_grow": args.as_grow,
        "skill_level": args.skill_level,
        "endurance": args.endurance,
        "layers": args.layers,
        "attack": getattr(args, "attack", None),
        "defense": getattr(args, "defense", None),
        "dmg_bonus_percent": getattr(args, "dmg_bonus", 0.0),
        "op_dmg_reduce_percent": getattr(args, "op_dmg_reduce", 0.0),
        "classify_type": getattr(args, "classify_type", "") or None,
        "classify_bonus_percent": getattr(args, "classify_bonus", 0.0),
        "op_classify_reduce_percent": getattr(args, "op_classify_reduce", 0.0),
        "final_bonus_percent": getattr(args, "final_bonus", 0.0),
        "op_final_reduce_percent": getattr(args, "op_final_reduce", 0.0),
        "tables_dir": _p(args.tables) if getattr(args, "tables", "") else None,
        "skill_id": getattr(args, "skill_id", None),
        "addition_rank": getattr(args, "addition_rank", 0),
    }
    loaded = coefs_from_table(Path(args.coefs)) if args.coefs else {"loaded": False, "coefs": {}}
    payload = evaluate(values, loaded.get("coefs") or None)
    payload["coef_file"] = loaded if args.coefs else load_coef_note(None)
    _print(payload, args.json)
    return 0


def cmd_research_sim_farm(args):
    from xian_skills.research.sim_farm import simulate_mijing_farming

    payload = simulate_mijing_farming(
        duration_seconds=args.duration,
        monster_hp=args.monster_hp,
        dps_per_target=args.dps,
        aoe_targets=args.aoe_targets,
        spawn_capacity=args.spawn_capacity,
        respawn_interval=args.respawn_interval,
        move_delay=args.move_delay,
        incense_bonus_spawns=args.incense_bonus,
        incense_hourly_cap=args.incense_cap,
    )
    _print(payload, args.json)
    return 0


def cmd_research_plan(args):
    from xian_skills.research.plan import plan

    _print(plan(args.question), args.json)
    return 0


def cmd_research_init(args):
    from xian_skills.research.plan import init_script

    cfg = _cfg(args)
    root = Path(args.dir) if args.dir else _warehouse(cfg).root / "research"
    _print(init_script(root, args.name), args.json)
    return 0


def cmd_runtime(args):
    from xian_skills.runtime.probe import frida_inspect, list_game_processes, require_yes

    require_yes(args.yes)
    cfg = _cfg(args)
    adb = _adb(cfg, args.device)
    payload = list_game_processes(adb)
    if args.pid:
        adb.run(["-s", adb.serial, "forward", f"tcp:{args.frida_port}", f"tcp:{args.frida_port}"], timeout=20)
        payload["frida"] = frida_inspect(f"127.0.0.1:{args.frida_port}", args.pid)
    _print(payload, args.json)
    return 0


def cmd_events(args):
    from xian_skills.events.analyze import analyze, to_markdown

    report = analyze(
        _p(args.tables),
        _p(args.other) if args.other else None,
        table_filter=getattr(args, "filter", "") or None,
        limit=getattr(args, "limit", 0) or 0,
    )
    if args.output:
        out_path = _p(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(to_markdown(report), encoding="utf-8")
        report["output"] = args.output
    _print(report, args.json, None if args.json or not args.output else to_markdown(report))
    return 0


def cmd_updates_compare(args):
    from xian_skills.updates.report import compare_dirs

    _print(compare_dirs(Path(args.left), Path(args.right)), args.json)
    return 0


def cmd_updates_report(args):
    from xian_skills.updates.report import report_from_tables

    payload = report_from_tables(
        _p(args.left),
        _p(args.right),
        _p(args.output),
        relation=getattr(args, "relation", "same-channel") or "same-channel",
        left_lua=_p(args.left_lua) if getattr(args, "left_lua", "") else None,
        right_lua=_p(args.right_lua) if getattr(args, "right_lua", "") else None,
    )
    _print(payload, args.json)
    return 0


def cmd_updates_records(args):
    from xian_skills.updates.records import diff_table_tree, to_markdown

    report = diff_table_tree(
        _p(args.left),
        _p(args.right),
        {"label": args.left_label, "version": args.left_version, "path": args.left},
        {"label": args.right_label, "version": args.right_version, "path": args.right},
        args.relation,
        merge_shards=not bool(getattr(args, "no_merge_shards", False)),
    )
    if args.output:
        out_path = _p(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(to_markdown(report), encoding="utf-8")
        json_path = out_path.with_suffix(".records.json") if out_path.suffix.lower() == ".json" else out_path.with_suffix(".json")
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report = {
            "out": args.output,
            "tables": len(report["tables"]),
            "summary": report.get("summary"),
            "relation": report["relation"],
            "warning": report["warning"],
        }
    _print(report, args.json)
    return 0


def cmd_updates_logic_diff(args):
    from xian_skills.updates.logic_diff import diff_lua_logic, format_logic_diff_markdown

    report = diff_lua_logic(_p(args.left), _p(args.right))
    md = format_logic_diff_markdown(report)
    if getattr(args, "output", ""):
        out_p = _p(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")
        report["output"] = str(out_p)
    _print(report, args.json, None if args.json else md)
    return 0


def cmd_updates_history(args):
    from xian_skills.updates.records import same_channel_history

    cfg = _cfg(args)
    snaps = _warehouse(cfg).list_snapshots(args.channel)
    _print(same_channel_history(snaps), args.json)
    return 0


def cmd_research_run(args):
    from xian_skills.research.run import run_question

    history, out = [], None
    if not args.brief:
        cfg = _cfg(args)
        history = _warehouse(cfg).list_snapshots(args.channel) if args.channel else []
        out = _p(args.output) if args.output else _warehouse(cfg).root / "research" / "latest"
    lua_root = _p(args.lua_root) if getattr(args, "lua_root", "") else None
    result = run_question(args.question, _p(args.catalog), out, history, lua_root=lua_root,
                          channel=args.channel, terms=args.term)
    _print(result, args.json)
    return 0


def cmd_player(args):
    from xian_skills.player import format_report, run

    result = run(args, None if args.action == "demo" else _cfg(args).data_dir)
    _print(result, args.json, format_report(result))
    return 0


def cmd_cache_clean(args):
    if not args.yes:
        raise NeedConfirm("只会删除数据目录里的 cache。快照、抓包和研究笔记会保留。确认后加 --yes。")
    _print(_warehouse(_cfg(args)).clean_cache(), args.json)
    return 0


def cmd_install(args):
    from xian_skills.install.apply import format_install_report, install_skills, skills_source, write_receipt
    from xian_skills.install.registry import parse_platform_selection

    app_home = home_dir()
    user_home = user_profile_dir()
    proj_path = _p(args.project) if args.project else None
    install_user = bool(args.user or not args.project)
    dry_run = args.dry_run or args.check
    if args.check and args.force:
        raise XianError("--check 只检查副本，不能与 --force 一起使用。")

    selection = parse_platform_selection(
        args.platform,
        user_home=user_home,
        project=proj_path,
        install_user=install_user,
    )

    if not dry_run:
        _write_launcher()

    payload = install_skills(
        skills_source(args.source),
        user_home,
        proj_path,
        selection["selected"],
        force=args.force,
        backup_root=app_home / "backup",
        install_user=install_user,
        dry_run=dry_run,
        dist_root=app_home / "dist",
    )
    payload["selection_mode"] = selection["mode"]
    payload["app_home"] = str(app_home)
    if selection.get("fallback_shared_only"):
        payload["selection_note"] = (
            "未检测到已安装的特定 AI 客户端配置，已按默认非侵入策略仅部署通用共享目录（.agents/skills）；"
            "如需预装指定客户端请加 --platform <id>，或加 --platform all 全量生成。"
        )
    if selection["mode"] in {"auto", "auto-default"}:
        payload["detected_platforms"] = [
            pid for pid, det in selection["detections"].items() if det.get("detected")
        ]

    if args.check:
        rows = [row for row in payload["results"] if row["scope"] != "zip"]
        if not rows:
            raise XianError("所选平台没有可检查的技能目录。ZIP 导入后须在客户端手动验证。")
        differences = [
            {"scope": row["scope"], "path": row["path"], "platform": row["platform"],
             "state": "missing" if row["status"] == "would-install" else "different"}
            for row in rows if row["status"] != "unchanged"
        ]
        result = {"checked": len(rows), "differences": differences, "ok": not differences,
                  "manual_platforms": sorted({row["platform"] for row in payload["zips"]})}
        lines = [f"已检查 {len(rows)} 个目录目标，{len(differences)} 个缺失或与源码不同。"]
        for row in differences:
            label = "缺失" if row["state"] == "missing" else "内容不同"
            lines.append(f"  [{row['platform']}/{row['scope']}] {label}：{row['path']}")
        if differences:
            lines.append("核对本地修改后，去掉 --check 进行安装；已修改的副本需加 --force 备份再更新。")
        if result["manual_platforms"]:
            lines.append("ZIP 需手动验证：" + ", ".join(result["manual_platforms"]))
        _print(result, args.json, "\n".join(lines))
        return 3 if differences else 0
    if not dry_run:
        write_receipt(app_home / "install.json", payload)

    _print(payload, args.json, format_install_report(payload))
    return 0


def cmd_platforms(args):
    from xian_skills.install.registry import (
        build_legacy_platforms_view,
        detect_all_platforms,
        format_platforms_table,
        get_platform_spec,
    )

    view = build_legacy_platforms_view()
    raw_filter = getattr(args, "platform", "") or ""
    if raw_filter.strip():
        wanted: list[str] = []
        for token in (part.strip() for part in raw_filter.split(",") if part.strip()):
            spec = get_platform_spec(token)
            if spec.id not in wanted:
                wanted.append(spec.id)
        view = {pid: view[pid] for pid in wanted}

    show_detect = bool(getattr(args, "detect", False))
    if show_detect:
        proj = _p(args.project) if getattr(args, "project", "") else None
        detections = detect_all_platforms(user_home=user_profile_dir(), project=proj)
        for pid, row in view.items():
            row["detection"] = detections.get(pid)

    _print(view, args.json, format_platforms_table(view, show_detect=show_detect))
    return 0


def cmd_emulators(args):
    from xian_skills.device.emulators.registry import (
        ALAS_REFERENCE_METADATA,
        EMULATOR_SPECS,
        discover_all_instances,
        discover_emulators,
        format_emulators_report,
        resolve_emulator_filter,
    )
    from xian_skills.device.emulators.winreg_probe import ProbeContext

    cfg = _cfg(args)
    filter_type = args.type or cfg.data.get("emulator_type") or "auto"
    allowed = resolve_emulator_filter(filter_type)
    probe = ProbeContext(
        explicit_emulator_type=filter_type,
        explicit_emulator_path=cfg.data.get("emulator_path") or "",
        explicit_emulator_instance=cfg.data.get("emulator_instance") or "",
    )
    installs = discover_emulators(probe)
    instances = discover_all_instances(probe, installs=installs)
    specs = [
        spec.to_dict()
        for spec in EMULATOR_SPECS
        if allowed is None or spec.id in allowed
    ]
    payload = {
        "configured_type": filter_type,
        "supported_specs": specs,
        "installs": [item.to_dict() for item in installs],
        "instances": [item.to_dict() for item in instances],
        "reference": ALAS_REFERENCE_METADATA,
    }
    _print(payload, args.json, format_emulators_report(payload))
    return 0


def cmd_devices(args):
    from xian_skills.device.select import select_adb

    cfg = _cfg(args)
    auto_conn = bool(cfg.data.get("auto_connect", True)) and not getattr(args, "no_connect", False)
    report = select_adb(
        cfg.data.get("adb_path") or "",
        auto_connect=auto_conn,
        emulator_type=cfg.data.get("emulator_type") or "auto",
        emulator_path=cfg.data.get("emulator_path") or "",
        emulator_instance=cfg.data.get("emulator_instance") or "",
        target_device=cfg.data.get("device") or "",
    )
    lines = [
        f"当前选中 ADB：{report.get('adb') or '未找到'} (来源: {report.get('source') or '未知'})",
    ]
    if report.get("note"):
        lines.append(f"说明：{report['note']}")
    if report.get("diagnosis"):
        lines.append(f"诊断：{report['diagnosis']}")
    devs = report.get("devices") or []
    if devs:
        lines.append("已检测 ADB 设备列表：")
        for d in devs:
            inst_label = d.get("display_name") or d.get("instance_name") or ""
            inst_suffix = f" / 实例={inst_label}" if inst_label else ""
            lines.append(
                f"  - {d['serial']} [{d['state']}] 品牌={d.get('brand') or d.get('emulator_type')}{inst_suffix} "
                f"(关联={d.get('match_status')})"
            )
    else:
        lines.append("当前没有已连接的 ADB 设备。")
    _print(report, args.json, "\n".join(lines))
    return 0


def cmd_mcp_serve(args):
    from xian_skills.mcp.server import run_stdio_server

    return run_stdio_server(_cfg(args))


def cmd_mcp_config(args):
    from xian_skills.mcp.config_helper import apply_claude_desktop_config

    app_home = home_dir()
    payload = apply_claude_desktop_config(
        config_file=args.target_config or None,
        write=bool(args.write),
        app_home=app_home,
        backup_root=app_home / "backup",
        user_home=user_profile_dir(),
    )
    lines = [
        f"状态: {payload['status']} | 目标配置: {payload['config_path']}",
    ]
    if payload.get("backup_path"):
        lines.append(f"已备份原配置至: {payload['backup_path']}")
    lines.append("Claude Desktop MCP 配置片段:")
    lines.append(payload["snippet_json"])
    for warn in payload.get("warnings") or []:
        lines.append(f"注意: {warn}")
    _print(payload, args.json, "\n".join(lines))
    return 0


def _add_common(parser):
    parser.add_argument("--json", action="store_true", help="机器可读 JSON 输出")
    parser.add_argument("--config", default="", help="配置文件路径")


def build_parser() -> argparse.ArgumentParser:
    from datetime import date

    parser = argparse.ArgumentParser(prog="xian", description="一念逍遥本地客户端研究工具 · 用 status --no-device 检查已有数据")
    parser.add_argument("--version", action="version", version=__version__)
    _add_common(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    player = sub.add_parser("player", help="记录每日资源收支、设置目标、比较消费方案")
    player.set_defaults(func=cmd_player)
    actions = player.add_subparsers(dest="action", required=True)
    actions.add_parser("demo", help="用内存中的示例数据试算，不读写个人账本")
    record = actions.add_parser("record", help="记录当天收支合计，不是追加单笔流水")
    goal = actions.add_parser("goal", help="设置或更新目标余额")
    plan = actions.add_parser("plan", help="汇总近期收支并按最后记录日试算")
    for action in (record, goal, plan):
        action.add_argument("--profile", default="默认", help="本地角色代号，不填账号标识")
        action.add_argument("--item", required=True, help="资源名称")
    record.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    record.add_argument("--opening", type=int, help="首日期初余额，仅第一次记录必填")
    record.add_argument("--income", type=int, default=0, help="当天总收入，默认 0")
    record.add_argument("--expense", type=int, default=0, help="当天总支出，默认 0")
    record.add_argument("--replace", action="store_true", help="更正已有日期的整日合计")
    goal.add_argument("--target", required=True, type=int, help="期望攒到的总量")
    plan.add_argument("--days", type=int, default=7, help="统计最近几个自然日，默认 7")
    plan.add_argument("--daily", type=int, help="用假设日净增替代历史日均净增")
    plan.add_argument("--spend", type=int, default=[], action="append", help="一次性花费，可重复以比较多个方案")

    doctor = sub.add_parser("doctor", help="检查 Python、依赖、adb 和模拟器")
    doctor.add_argument("--no-device", action="store_true")
    doctor.set_defaults(func=cmd_doctor)

    init = sub.add_parser("init", help="写入配置并创建数据目录")
    init.add_argument("--data-dir", default="")
    init.add_argument("--adb", default="")
    init.add_argument("--device", default="")
    init.add_argument("--emulator-type", dest="emulator_type", default="", help="模拟器类型 ID/家族（默认 auto）")
    init.add_argument("--emulator-path", dest="emulator_path", default="", help="显式指定模拟器安装目录或主程序路径")
    init.add_argument("--emulator-instance", dest="emulator_instance", default="", help="显式指定多开实例名称或编号")
    init.add_argument("--decompiler", default="", help="显式配置外部 luajit-decompiler-v2 可执行文件路径")
    init.add_argument("--vgmstream", default="", help="显式配置外部 vgmstream-cli 可执行文件路径")
    init.add_argument("--ffmpeg", default="", help="显式配置外部 ffmpeg 可执行文件路径")
    init.add_argument("--yes", action="store_true", help="在当前虚拟环境安装 Python 依赖")
    init.set_defaults(func=cmd_init)

    emulators = sub.add_parser("emulators", help="查看支持的模拟器矩阵及本机静态发现的安装与多开实例")
    emulators.add_argument("--type", default="", help="按模拟器类型 ID、别名或家族过滤")
    emulators.set_defaults(func=cmd_emulators)

    devices_cmd = sub.add_parser("devices", help="查看当前 ADB 选择与已连接设备的模拟器实例关联")
    devices_cmd.add_argument("--no-connect", dest="no_connect", action="store_true", help="仅列出当前 ADB 已知设备，不执行本地配置端口自动连接")
    devices_cmd.set_defaults(func=cmd_devices)

    status = sub.add_parser("status", help="汇总可用、未验证和可以提问的例子")
    status.add_argument("--no-device", action="store_true")
    status.add_argument("--device", default="")
    status.set_defaults(func=cmd_status)

    verify = sub.add_parser("verify", help="运行基础测试；可选检查真实设备")
    verify.add_argument("--device-check", action="store_true")
    verify.add_argument("--device", default="")
    verify.set_defaults(func=cmd_verify)

    client = sub.add_parser("client", help="客户端发现、同步和快照")
    client_sub = client.add_subparsers(dest="client_cmd", required=True)
    discover = client_sub.add_parser("discover")
    discover.add_argument("--device", default="")
    discover.set_defaults(func=cmd_client_discover)
    version = client_sub.add_parser("version")
    version.add_argument("--device", default="")
    version.set_defaults(func=cmd_client_discover)
    imported = client_sub.add_parser("import-dir")
    imported.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    imported.add_argument("--version", default="auto", help="客户端版本号（默认 auto 自动从 version.txt 识别）")
    imported.add_argument("--src", required=True, help="热更 files 目录、含 files+apk 的父目录或单个 .apk")
    imported.add_argument("--apk", default="", help="可选：显式指定 base.apk 文件或含 Split APK 的目录以执行双源合并")
    imported.set_defaults(func=cmd_client_import)
    for name in ("pull", "sync"):
        sync = client_sub.add_parser(name)
        sync.add_argument("--channel", required=True, choices=("official", "zhengdao"))
        sync.add_argument("--device", default="")
        sync.add_argument("--include", default="", help="逗号分隔的相对路径，用于小范围提取")
        sync.add_argument("--yes", action="store_true")
        sync.set_defaults(func=cmd_client_sync)
    snaps = client_sub.add_parser("snapshots")
    snaps.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    snaps.set_defaults(func=cmd_client_snapshots)
    inspect_cmd = client_sub.add_parser("inspect", help="检查本地快照的数据源覆盖、分类数量与完整性状态")
    inspect_cmd.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    inspect_cmd.add_argument("--snapshot", default="latest", help="快照编号，默认 latest")
    inspect_cmd.set_defaults(func=cmd_client_inspect)
    diff = client_sub.add_parser("diff")
    diff.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    diff.add_argument("--left", required=True)
    diff.add_argument("--right", required=True)
    diff.set_defaults(func=cmd_client_diff)
    materialize = client_sub.add_parser("materialize")
    materialize.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    materialize.add_argument("--snapshot", required=True)
    materialize.add_argument("--dest", required=True)
    materialize.set_defaults(func=cmd_client_materialize)

    lua = sub.add_parser("lua", help="解密、反编译、导表、索引与标准一键构建")
    lua_sub = lua.add_subparsers(dest="lua_cmd", required=True)
    lbuild = lua_sub.add_parser("build", help="从本地快照或客户端目录一键执行 Lua64+Lua32 差集解包、增量反编译、config_lua 导表与建索引")
    lbuild.add_argument("--channel", default="official", choices=("official", "zhengdao"))
    lbuild.add_argument("--snapshot", default="latest", help="快照编号（默认 latest）")
    lbuild.add_argument("--src", default="", help="可选：直接指定本地客户端目录替代快照")
    lbuild.add_argument("--apk", default="", help="可选：配合 --src 指定 base.apk 或 APK 目录")
    lbuild.add_argument("--version", default="", help="可选：覆盖版本号标注")
    lbuild.add_argument("--output", default="", help="可选：输出工作目录（默认写入仓库 lua/<channel>/<snapshot>/）")
    lbuild.add_argument("--workers", type=int, default=0, help="并发线程数（默认自动）")
    lbuild.add_argument("--with-constants", dest="with_constants", action="store_true", help="同时生成字节码常量池索引 constants_index.json")
    lbuild.set_defaults(func=cmd_lua_build)
    decode = lua_sub.add_parser("decode")
    decode.add_argument("--input", required=True)
    decode.add_argument("--output", required=True)
    decode.add_argument("--tag", default="Lua64")
    decode.add_argument("--raw", action="store_true", help="输入已经是 TextAsset 字节，只做 XOR")
    decode.add_argument("--limit", type=int)
    decode.set_defaults(func=cmd_lua_decode)
    decompile = lua_sub.add_parser("decompile")
    decompile.add_argument("--input", required=True)
    decompile.add_argument("--output", required=True)
    decompile.add_argument("--limit", type=int)
    decompile.add_argument("--workers", type=int, default=0)
    decompile.add_argument("--match", default="", help="按相对路径正则筛选待反编译文件")
    decompile.set_defaults(func=cmd_lua_decompile)
    tables = lua_sub.add_parser("tables")
    tables.add_argument("--input", required=True)
    tables.add_argument("--output", required=True)
    tables.add_argument("--workers", type=int, default=0)
    tables.add_argument("--include-non-config", dest="include_non_config", action="store_true", help="取消默认的仅导出 config_lua 限制")
    tables.set_defaults(func=cmd_lua_tables)
    constants = lua_sub.add_parser("constants")
    constants.add_argument("--input", required=True, help="单个已解密字节码文件或目录")
    constants.add_argument("--output", default="")
    constants.set_defaults(func=cmd_lua_constants)
    index = lua_sub.add_parser("index")
    index.add_argument("--lua", default="")
    index.add_argument("--tables", default="")
    index.add_argument("--constants", default="", help="可选：已解密字节码目录以生成常量索引")
    index.add_argument("--output", required=True)
    index.set_defaults(func=cmd_lua_index)
    bc_grep = lua_sub.add_parser("bc-grep", help="在未反编译的已解密 LuaJIT 字节码中快速搜索字符串与常量")
    bc_grep.add_argument("--root", required=True)
    bc_grep.add_argument("--q", required=True)
    bc_grep.add_argument("--regex", action="store_true")
    bc_grep.add_argument("--case-sensitive", dest="case_sensitive", action="store_true")
    bc_grep.add_argument("--limit", type=int, default=80)
    bc_grep.set_defaults(func=cmd_lua_bc_grep)
    ext_fn = lua_sub.add_parser("extract-fn", help="从大型反编译 Lua 文件按函数名或行号区间精准切片")
    ext_fn.add_argument("--file", required=True)
    ext_fn.add_argument("--func", default="", help="逗号分隔的函数名或方法短名；留空且未传 --lines 时列出文件内全部函数与行号")
    ext_fn.add_argument("--lines", default="", help="可选：按行号区间切取（格式 start:end，如 1400:1480）")
    ext_fn.add_argument("--output", default="")
    ext_fn.set_defaults(func=cmd_lua_extract_fn)

    query = sub.add_parser("query", help="查询索引或一张表")
    query.add_argument("--index", default="")
    query.add_argument("--kind", default="table", choices=("file", "table", "field", "func", "const"))
    query.add_argument("--q", default="")
    query.add_argument("--table", default="")
    query.add_argument("--field", default="")
    query.add_argument("--op", default="")
    query.add_argument("--value", default="")
    query.add_argument("--limit", type=int, default=50)
    query.add_argument("--catalog", default="")
    query.add_argument("--build-catalog", dest="build_catalog", default="")
    query.add_argument("--output", default="")
    query.add_argument("--link", default="")
    query.add_argument("--link-mode", dest="link_mode", default="all", choices=("all", "semantic"))
    query.add_argument("--max-depth", dest="max_depth", type=int, default=16)
    query.add_argument("--tables-dir", default="")
    query.add_argument("--channel", default="")
    query.add_argument("--version", default="")
    query.add_argument("--snapshot", default="")
    query.set_defaults(func=cmd_query)

    search = sub.add_parser("search", help="在 lua/json/文本里搜索（支持行号、上下文与内嵌换行切分）")
    search.add_argument("--root", required=True)
    search.add_argument("--q", required=True)
    search.add_argument("--regex", action="store_true")
    search.add_argument("--context", type=int, default=0, help="匹配行前后附带上下文行数")
    search.add_argument("--limit", type=int, default=40)
    search.set_defaults(func=cmd_search)

    capture = sub.add_parser("capture", help="采集和解析本机会话")
    capture_sub = capture.add_subparsers(dest="capture_cmd", required=True)
    start = capture_sub.add_parser("start")
    start.add_argument("--session", required=True)
    start.add_argument("--device", default="")
    start.add_argument("--out", default="")
    start.add_argument("--profile", default="full", choices=("full", "mijing", "pvp", "combat"))
    start.add_argument("--minutes", type=float, default=0)
    start.add_argument("--rotate-mb", type=int, default=16)
    start.add_argument("--yes", action="store_true")
    start.set_defaults(func=cmd_capture_start)
    stop = capture_sub.add_parser("stop")
    stop.add_argument("--session", default="")
    stop.add_argument("--out", default="")
    stop.add_argument("--device", default="")
    stop.set_defaults(func=cmd_capture_stop)
    capture_sub.add_parser("status").set_defaults(func=cmd_capture_status)
    parse = capture_sub.add_parser("parse")
    parse.add_argument("--pcap", required=True)
    parse.add_argument("--output", required=True)
    parse.add_argument("--profile", default="full")
    parse.set_defaults(func=cmd_capture_parse)
    stats = capture_sub.add_parser("stats")
    stats.add_argument("--jsonl", required=True)
    stats.set_defaults(func=cmd_capture_stats)
    battles = capture_sub.add_parser("battles", help="从用户授权的 cap.jsonl 切分切磋/战斗场次并提取默认脱敏属性面板")
    battles.add_argument("--jsonl", required=True)
    battles.add_argument("--no-redact", dest="no_redact", action="store_true", help="不在输出中掩码实体 RID")
    battles.add_argument("--output", default="")
    battles.set_defaults(func=cmd_capture_battles)

    assets = sub.add_parser("assets", help="按清单定位并导出图片、模型、层级树、音频和视频")
    assets_sub = assets.add_subparsers(dest="assets_cmd", required=True)
    export = assets_sub.add_parser("export", help="无覆盖导出贴图、Sprite、网格、Prefab 层级树、Typetree、音频和视频")
    export.add_argument("--input", required=True)
    export.add_argument("--output", required=True)
    export.add_argument("--kind", default="all", choices=("all", "texture", "mesh", "audio", "video", "hierarchy", "typetree"))
    export.add_argument("--limit", type=int)
    export.add_argument("--dedupe-identical", dest="dedupe_identical", action="store_true", help="对完全同内容哈希的资源合并导出并记入 dedup_manifest.json")
    export.set_defaults(func=cmd_assets)
    locate = assets_sub.add_parser("locate", help="通过 assets_manifest.json 按逻辑路径反查所属 .unity3d 包并可选直接导出")
    locate.add_argument("--q", required=True, help="逻辑资源路径关键词或正则（如 N757000 或 Assets/UI/Icons/ItemNew/）")
    locate.add_argument("--manifest", default="", help="可选：显式指定 assets_manifest.json 或客户端目录；留空则读取本地快照")
    locate.add_argument("--bundle-dir", dest="bundle_dir", default="", help="可选：本地 Bundle 目录")
    locate.add_argument("--channel", default="official", choices=("official", "zhengdao"))
    locate.add_argument("--snapshot", default="latest")
    locate.add_argument("--regex", action="store_true")
    locate.add_argument("--limit", type=int, default=50)
    locate.add_argument("--export", default="", help="可选：直接将命中的本地 Bundle 导出到该目录")
    locate.add_argument("--kind", default="texture", choices=("all", "texture", "mesh", "audio", "video", "hierarchy", "typetree"))
    locate.set_defaults(func=cmd_assets_locate)

    research = sub.add_parser("research", help="机制研究")
    research_sub = research.add_subparsers(dest="research_cmd", required=True)
    training = research_sub.add_parser("training", help="逐级核对神通研习的倍率增量、节点和材料消耗")
    training.add_argument("--tables", required=True, help="同一版本的导表目录")
    training.add_argument("--skill-id", required=True, type=int, help="skill 表中的技能 ID")
    training.add_argument("--from-level", required=True, type=int, help="当前研习等级，未研习填 0")
    training.add_argument("--to-level", required=True, type=int, help="目标研习等级")
    training.set_defaults(func=cmd_research_training)
    mijing = research_sub.add_parser("mijing", help="从秘境 jsonl 统计怪物分组；会抗和物攻是实验反解，不是服务端面板")
    mijing.add_argument("--jsonl", required=True, help="单场 cap.jsonl 或含 rounds/*/cap.jsonl 的会话目录")
    mijing.add_argument("--me", default="", help="可选：显式指定玩家 RID（默认自动识别 combat_user 实体）")
    mijing.add_argument("--tables", default="", help="可选：导表目录或 skill.lua.json 路径（默认自动使用仓库最新导表）")
    mijing.add_argument("--channel", default="official", choices=("official", "zhengdao"))
    mijing.add_argument("--skip-skills", dest="skip_skills", default="", help="逗号分隔的例外排除技能 ID（默认 4700,5900）")
    mijing.add_argument("--min-hits", dest="min_hits", type=int, default=3, help="会抗点估最小样本阈值（默认 3）")
    mijing.add_argument("--no-redact", dest="no_redact", action="store_true", help="不在输出中掩码玩家真实 RID")
    mijing.add_argument("--output", default="", help="可选：导出 Markdown 或 JSON 报告路径")
    mijing.set_defaults(func=cmd_research_mijing)
    pvp = research_sub.add_parser("pvp", help="实验用期望伤害估算。系数可来自 calc 表；连乘流水线不是服务端结算")
    pvp.add_argument("--hitrate", type=float, default=0)
    pvp.add_argument("--dodge", type=float, default=0)
    pvp.add_argument("--crit", type=float, default=0)
    pvp.add_argument("--crit-resist", dest="crit_resist", type=float, default=0)
    pvp.add_argument("--my-dim", dest="my_dim", type=float, default=0)
    pvp.add_argument("--op-dim", dest="op_dim", type=float, default=0)
    pvp.add_argument("--my-ex", dest="my_ex", type=float, default=0)
    pvp.add_argument("--op-ex", dest="op_ex", type=float, default=0)
    pvp.add_argument("--crit-damage", dest="crit_damage", type=float, default=150)
    pvp.add_argument("--op-crit-defense", dest="op_crit_defense", type=float, default=0)
    pvp.add_argument("--user-rank", dest="user_rank", type=int, default=0)
    pvp.add_argument("--skill-rank", dest="skill_rank", type=int, default=0)
    pvp.add_argument("--as-base", dest="as_base", type=float)
    pvp.add_argument("--as-grow", dest="as_grow", type=float, default=0)
    pvp.add_argument("--skill-level", dest="skill_level", type=int, default=1)
    pvp.add_argument("--endurance", type=float, default=0)
    pvp.add_argument("--layers", type=int, default=1)
    pvp.add_argument("--attack", type=float, default=None, help="可选：攻击面板（与 --defense 同时传入时启用完整期望伤害流水线）")
    pvp.add_argument("--defense", type=float, default=None, help="可选：对手防御面板")
    pvp.add_argument("--dmg-bonus", dest="dmg_bonus", type=float, default=0.0, help="通用物理/法术增伤百分比")
    pvp.add_argument("--op-dmg-reduce", dest="op_dmg_reduce", type=float, default=0.0, help="对手通用物理/法术减伤百分比")
    pvp.add_argument("--classify-type", dest="classify_type", default="", help="独立技能分类乘区类型（如 shentong/fabao/benyuan/xianshu）")
    pvp.add_argument("--classify-bonus", dest="classify_bonus", type=float, default=0.0, help="对应分类技能增伤百分比")
    pvp.add_argument("--op-classify-reduce", dest="op_classify_reduce", type=float, default=0.0, help="对手对应分类技能减伤百分比")
    pvp.add_argument("--final-bonus", dest="final_bonus", type=float, default=0.0, help="最终增伤百分比")
    pvp.add_argument("--op-final-reduce", dest="op_final_reduce", type=float, default=0.0, help="对手最终减伤百分比")
    pvp.add_argument("--tables", default="", help="可选：本地导表目录（配合 --skill-id 动态组装技能倍率与跨境界衰减）")
    pvp.add_argument("--skill-id", dest="skill_id", type=int, default=None, help="可选：指定技能 ID 动态计算倍率")
    pvp.add_argument("--addition-rank", dest="addition_rank", type=int, default=0, help="仙界进阶阶数。神通研习请用 research training")
    pvp.add_argument("--coefs", default="")
    pvp.set_defaults(func=cmd_research_pvp)
    sim_farm = research_sub.add_parser("sim-farm", help="按传入参数做刷怪时间步草图，不读取游戏刷怪表，不是合格攻击线")
    sim_farm.add_argument("--monster-hp", dest="monster_hp", type=float, required=True)
    sim_farm.add_argument("--dps", type=float, required=True, help="对单目标等效每秒伤害")
    sim_farm.add_argument("--aoe-targets", dest="aoe_targets", type=int, default=4)
    sim_farm.add_argument("--spawn-capacity", dest="spawn_capacity", type=int, default=6)
    sim_farm.add_argument("--respawn-interval", dest="respawn_interval", type=float, default=5.0)
    sim_farm.add_argument("--move-delay", dest="move_delay", type=float, default=0.8)
    sim_farm.add_argument("--incense-bonus", dest="incense_bonus", type=int, default=0)
    sim_farm.add_argument("--incense-cap", dest="incense_cap", type=int, default=0)
    sim_farm.add_argument("--duration", type=float, default=3600.0)
    sim_farm.set_defaults(func=cmd_research_sim_farm)
    analyze = research_sub.add_parser("analyze")
    analyze.add_argument("--question", required=True)
    analyze.set_defaults(func=cmd_research_plan)
    init_script = research_sub.add_parser("init-script")
    init_script.add_argument("--name", required=True)
    init_script.add_argument("--dir", default="")
    init_script.set_defaults(func=cmd_research_init)
    run = research_sub.add_parser("run", help="核对机制证据与限制，日常查询用 --brief")
    run.add_argument("--question", required=True)
    run.add_argument("--catalog", required=True)
    run.add_argument("--lua-root", dest="lua_root", default="", help="可选：反编译 Lua 目录以同步采集代码证据")
    run.add_argument("--channel", default="")
    run.add_argument("--term", action="append", help="指定 Lua 字段或函数名替代自动猜词，可重复")
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--brief", action="store_true", help="只读摘要，不写报告，不遍历跨表 ID 关联")
    mode.add_argument("--output", default="")
    run.set_defaults(func=cmd_research_run)

    runtime = sub.add_parser("runtime", help="查看本机进程；可选 Frida 模块检查")
    runtime_sub = runtime.add_subparsers(dest="runtime_cmd", required=True)
    probe = runtime_sub.add_parser("probe")
    probe.add_argument("--device", default="")
    probe.add_argument("--pid", type=int)
    probe.add_argument("--frida-port", type=int, default=27042)
    probe.add_argument("--yes", action="store_true")
    probe.set_defaults(func=cmd_runtime)

    events = sub.add_parser("events", help="活动配置分析")
    events_sub = events.add_subparsers(dest="events_cmd", required=True)
    event_analyze = events_sub.add_parser("analyze")
    event_analyze.add_argument("--tables", required=True)
    event_analyze.add_argument("--other", default="")
    event_analyze.add_argument("--filter", default="", help="按表名正则筛选活动表")
    event_analyze.add_argument("--limit", type=int, default=0, help="限制返回活动表数量")
    event_analyze.add_argument("--output", default="")
    event_analyze.set_defaults(func=cmd_events)

    updates = sub.add_parser("updates", help="版本对比、分片合表差异、非配置 Lua 逻辑 diff 和报告")
    updates_sub = updates.add_subparsers(dest="updates_cmd", required=True)
    compare = updates_sub.add_parser("compare")
    compare.add_argument("--left", required=True)
    compare.add_argument("--right", required=True)
    compare.set_defaults(func=cmd_updates_compare)
    report = updates_sub.add_parser("report")
    report.add_argument("--left", required=True)
    report.add_argument("--right", required=True)
    report.add_argument("--left-lua", dest="left_lua", default="", help="可选：旧版反编译 Lua 目录（若传入 lua build 工作区根目录则自动识别 src/）")
    report.add_argument("--right-lua", dest="right_lua", default="", help="可选：新版反编译 Lua 目录")
    report.add_argument("--relation", default="same-channel", choices=("same-channel", "cross-channel"))
    report.add_argument("--output", required=True)
    report.set_defaults(func=cmd_updates_report)
    records = updates_sub.add_parser("records")
    records.add_argument("--left", required=True)
    records.add_argument("--right", required=True)
    records.add_argument("--relation", default="cross-channel", choices=("cross-channel", "same-channel"))
    records.add_argument("--left-label", default="左侧")
    records.add_argument("--right-label", default="右侧")
    records.add_argument("--left-version", default="")
    records.add_argument("--right-version", default="")
    records.add_argument("--no-merge-shards", dest="no_merge_shards", action="store_true", help="禁用默认的 *_partN 分片合表对比")
    records.add_argument("--output", default="")
    records.set_defaults(func=cmd_updates_records)
    ldiff = updates_sub.add_parser("logic-diff", help="对比两套反编译非配置 Lua 业务逻辑代码差异")
    ldiff.add_argument("--left", required=True)
    ldiff.add_argument("--right", required=True)
    ldiff.add_argument("--output", default="")
    ldiff.set_defaults(func=cmd_updates_logic_diff)
    history = updates_sub.add_parser("history")
    history.add_argument("--channel", required=True, choices=("official", "zhengdao"))
    history.set_defaults(func=cmd_updates_history)

    tools = sub.add_parser("tools", help="准备外部工具")
    tools_sub = tools.add_subparsers(dest="tools_cmd", required=True)
    decompiler = tools_sub.add_parser("decompiler")
    decompiler.add_argument("--install", action="store_true")
    decompiler.add_argument("--yes", action="store_true")
    decompiler.set_defaults(func=cmd_tools_decompiler)

    cache = sub.add_parser("cache", help="只清理可再生缓存")
    cache_sub = cache.add_subparsers(dest="cache_cmd", required=True)
    clean = cache_sub.add_parser("clean")
    clean.add_argument("--yes", action="store_true")
    clean.set_defaults(func=cmd_cache_clean)

    install = sub.add_parser("install", help="安装技能到目标 AI Agent 平台目录或生成上传包")
    install.add_argument(
        "--platform",
        default="",
        help="逗号分隔的平台 ID/别名，或 auto（默认按检测与共享目录安装）、all（全量安装全部已注册平台）",
    )
    install.add_argument("--project", default="", help="安装到该项目目录；仅指定 --project 时不写用户目录")
    install.add_argument("--user", action="store_true", help="安装到当前用户的 AI 客户端技能目录")
    install.add_argument("--source", default="", help="指定权威 skills 源目录")
    install.add_argument("--force", action="store_true", help="目标已有不同内容时先备份再覆盖")
    mode = install.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="预览安装计划、去重与冲突，不写入任何文件")
    mode.add_argument("--check", action="store_true", help="只检查目录副本与源码是否一致，缺失或不同返回 3")
    install.set_defaults(func=cmd_install)

    platforms = sub.add_parser("platforms", help="查看支持的 AI Agent 平台规范、路径与检测状态")
    platforms.add_argument("--detect", action="store_true", help="轻量检测本机已安装的目标 AI 客户端")
    platforms.add_argument("--platform", default="", help="按逗号分隔的平台 ID 或别名过滤")
    platforms.add_argument("--project", default="", help="可选项目路径，用于检测项目级客户端标记")
    platforms.set_defaults(func=cmd_platforms)

    mcp_serve = sub.add_parser("mcp-serve", help="启动本地安全只读 MCP stdio 服务（供 Claude Desktop 等连接）")
    mcp_serve.set_defaults(func=cmd_mcp_serve)

    mcp_cfg = sub.add_parser("mcp-config", help="生成或安全合并写入 Claude Desktop 本地只读 MCP 配置")
    mcp_cfg.add_argument("--write", action="store_true", help="备份后幂等写入 claude_desktop_config.json（保留其他 MCP 服务）")
    mcp_cfg.add_argument("--target-config", dest="target_config", default="", help="显式指定目标配置文件路径")
    mcp_cfg.set_defaults(func=cmd_mcp_config)
    return parser


def _prepare_argv(argv):
    raw = list(sys.argv[1:] if argv is None else argv)
    as_json = False
    config = ""
    cleaned = []
    index = 0
    while index < len(raw):
        if raw[index] == "--json":
            as_json = True
            index += 1
            continue
        if raw[index] == "--config" and index + 1 < len(raw):
            config = raw[index + 1]
            index += 2
            continue
        cleaned.append(raw[index])
        index += 1
    return cleaned, as_json, config


def main(argv=None) -> int:
    parser = build_parser()
    cleaned, as_json, config = _prepare_argv(argv)
    args = parser.parse_args(cleaned)
    args.json = bool(as_json or getattr(args, "json", False))
    if config:
        args.config = config
    try:
        return args.func(args)
    except NeedConfirm as exc:
        return _fail({"error": str(exc), "confirm": True, **(exc.payload or {})}, args, exc.code)
    except (XianError, EnvError) as exc:
        return _fail({"error": str(exc), **(exc.payload or {})}, args, exc.code)
    except KeyError as exc:
        return _fail({"error": str(exc)}, args, 1)


def _fail(payload, args, code: int) -> int:
    """MCP stdio must keep stdout protocol-clean, including startup failures."""
    if getattr(args, "cmd", None) == "mcp-serve":
        sys.stderr.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return code
    _print(payload, getattr(args, "json", False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
