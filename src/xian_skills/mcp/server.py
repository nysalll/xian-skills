"""Safe, strictly read-only MCP stdio server for local research queries."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import BinaryIO, TextIO

from xian_skills.config.model import Config, is_reparse_link, load_config, path_contains_reparse
from xian_skills.errors import XianError
from xian_skills.protocol.redact import redact
from xian_skills.version import __version__

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2025-03-26"

ALLOWED_WAREHOUSE_SUBDIRS = frozenset(
    {
        "indexes",
        "lua",
        "reports",
        "events",
        "research",
        "official",
        "zhengdao",
    }
)

BLOCKED_SUBDIRS = frozenset({"captures", "blobs", "cache"})
BLOCKED_SUFFIXES = frozenset({".pcap", ".pcapng", ".jsonl", ".apk", ".unity3d", ".exe", ".dll"})

FORBIDDEN_TOOL_NAMES = frozenset(
    {
        "shell",
        "bash",
        "cmd",
        "powershell",
        "exec",
        "run_command",
        "client_sync",
        "client_pull",
        "capture_start",
        "capture_stop",
        "runtime_probe",
        "tools_decompiler",
        "cache_clean",
        "read_file",
        "write_file",
    }
)

SERVER_INSTRUCTIONS = (
    "xian-skills local read-only MCP server. "
    "Provides safe read-only access to tool version, redacted local warehouse status, "
    "existing snapshot manifests, exported config catalogs/tables, and client-side PVP math. "
    "Operations requiring --yes (client pull/sync, packet capture, adb root, runtime probe, "
    "binary download, cache clean) and arbitrary shell/file access are strictly disabled."
)


def check_optional_mcp_sdk() -> dict:
    """Inspect whether the external `mcp` SDK is installed; stdlib transport works without it."""
    try:
        import importlib.util

        spec = importlib.util.find_spec("mcp")
        return {
            "external_sdk_installed": spec is not None,
            "transport": "stdlib-jsonrpc-stdio",
            "degraded": False,
        }
    except Exception:
        return {
            "external_sdk_installed": False,
            "transport": "stdlib-jsonrpc-stdio",
            "degraded": False,
        }


def _scrub_path_token(text: str, raw: str, token: str) -> str:
    if not raw or len(raw) < 3:
        return text
    variants = {raw, raw.replace("\\", "/"), raw.replace("/", "\\")}
    for item in sorted((v for v in variants if v), key=len, reverse=True):
        text = re.sub(re.escape(item), token, text, flags=re.IGNORECASE)
    return text


def _sanitize_text(text: str, data_root: Path | None = None) -> str:
    cleaned = str(text or "")
    replacements: list[tuple[str, str]] = []
    if data_root is not None:
        try:
            replacements.append((str(data_root.resolve()), "<XIAN_DATA>"))
        except OSError:
            pass
        replacements.append((str(data_root), "<XIAN_DATA>"))
    for key, token in (
        ("XIAN_DATA", "<XIAN_DATA>"),
        ("XIAN_HOME", "<USER_HOME>"),
        ("LOCALAPPDATA", "<USER_HOME>"),
        ("APPDATA", "<USER_HOME>"),
        ("USERPROFILE", "<USER_HOME>"),
        ("HOME", "<USER_HOME>"),
    ):
        raw = os.environ.get(key) or ""
        if len(raw) > 3:
            replacements.append((raw, token))
    seen: set[str] = set()
    for raw, token in sorted(replacements, key=lambda item: len(item[0]), reverse=True):
        marker = os.path.normcase(raw)
        if marker in seen:
            continue
        seen.add(marker)
        cleaned = _scrub_path_token(cleaned, raw, token)
    return cleaned


def _sanitize_payload(value, data_root: Path | None = None):
    redacted = redact(value)
    if isinstance(redacted, dict):
        return {str(k): _sanitize_payload(v, data_root) for k, v in redacted.items()}
    if isinstance(redacted, list):
        return [_sanitize_payload(item, data_root) for item in redacted]
    if isinstance(redacted, str):
        return _sanitize_text(redacted, data_root)
    return redacted


def _resolve_warehouse_subpath(
    data_dir: Path,
    raw_subpath: str,
    *,
    expect_dir: bool = False,
    expect_file: bool = False,
    allowed_roots: frozenset[str] = ALLOWED_WAREHOUSE_SUBDIRS,
) -> Path:
    if not isinstance(raw_subpath, str) or not raw_subpath.strip():
        raise ValueError("subpath 不能为空。")
    cleaned = raw_subpath.strip().replace("\\", "/")
    if cleaned.startswith("/") or ":" in cleaned.split("/")[0]:
        raise ValueError("禁止传入绝对路径或盘符路径；仅允许数据仓库内的相对子路径。")
    parts = [p for p in cleaned.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("禁止路径穿越（..）。")
    if parts[0] in BLOCKED_SUBDIRS or parts[0] not in allowed_roots:
        raise ValueError(f"子目录 '{parts[0]}' 不在允许的只读查询范围内。")

    if path_contains_reparse(data_dir):
        raise ValueError("数据仓库根目录不能是符号链接或目录联接。")
    root_resolved = data_dir.resolve()
    candidate = data_dir.joinpath(*parts)

    # Reject symlinks and junctions on the unresolved path before resolve() follows them.
    if path_contains_reparse(candidate):
        raise ValueError("禁止通过符号链接或目录联接访问数据仓库路径。")
    walk = data_dir
    for seg in parts:
        walk = walk / seg
        if is_reparse_link(walk):
            raise ValueError("禁止通过符号链接或目录联接访问数据仓库路径。")

    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError("目标路径越出数据仓库根目录。") from exc

    if any(seg in BLOCKED_SUBDIRS for seg in resolved.relative_to(root_resolved).parts):
        raise ValueError("禁止访问受保护子目录（如 captures / blobs）。")
    if resolved.suffix.lower() in BLOCKED_SUFFIXES:
        raise ValueError(f"禁止读取受限文件类型：{resolved.suffix}")

    if expect_dir and not resolved.is_dir():
        raise XianError(f"数据仓库内不存在该目录：{cleaned}")
    if expect_file and not resolved.is_file():
        raise XianError(f"数据仓库内不存在该文件：{cleaned}")
    return resolved


def _validate_int(val, name: str, minimum: int, maximum: int, default: int) -> int:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"参数 '{name}' 必须是整数。")
    if val < minimum or val > maximum:
        raise ValueError(f"参数 '{name}' 超出允许范围 [{minimum}, {maximum}]。")
    return val


def _validate_number(val, name: str, default: float = 0.0) -> float:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"参数 '{name}' 必须是数值。")
    return float(val)


TOOL_DEFINITIONS: tuple[dict, ...] = (
    {
        "name": "xian_version",
        "description": "Get xian-skills CLI version, MCP transport mode, and read-only capability boundaries.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "xian_status_summary",
        "description": "Get redacted local environment and snapshot warehouse summary without probing ADB or processes.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "xian_snapshots_list",
        "description": "List existing local snapshots for official or zhengdao channel in the xian-skills warehouse.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel": {
                    "type": "string",
                    "enum": ["official", "zhengdao"],
                    "description": "Game client channel ('official' or 'zhengdao').",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 20,
                },
            },
            "required": ["channel"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "xian_catalog_query",
        "description": "Search Chinese item/skill/system names or tables inside an existing catalog under indexes/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog_subpath": {
                    "type": "string",
                    "description": "Relative directory path under warehouse (must start with 'indexes/').",
                },
                "query": {
                    "type": "string",
                    "description": "Search keyword (e.g. '青铜丹房').",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 25,
                },
            },
            "required": ["catalog_subpath", "query"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "xian_table_query",
        "description": "Filter records in an exported JSON config table or trace cross-table ID references under lua/ or indexes/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_subpath": {
                    "type": "string",
                    "description": "Relative JSON table file path under warehouse (e.g. 'lua/official_tables/item.lua.json').",
                },
                "tables_dir_subpath": {
                    "type": "string",
                    "description": "Relative exported tables directory under warehouse for cross-table link_id lookup.",
                },
                "field": {"type": "string"},
                "op": {
                    "type": "string",
                    "enum": ["eq", "ne", "gt", "ge", "lt", "le", "contains"],
                },
                "value": {"type": "string"},
                "link_id": {
                    "type": "string",
                    "description": "Item/skill/reward ID for recursive cross-table reference lookup.",
                },
                "link_mode": {
                    "type": "string",
                    "enum": ["all", "semantic"],
                    "default": "semantic",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 25,
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "xian_research_pvp_calc",
        "description": "Evaluate client-side PVP hit/crit/reduction formula estimates (includes client-vs-server limitation notice).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hitrate": {"type": "number", "default": 0},
                "dodge": {"type": "number", "default": 0},
                "crit": {"type": "number", "default": 0},
                "crit_resist": {"type": "number", "default": 0},
                "my_dim": {"type": "number", "default": 0},
                "op_dim": {"type": "number", "default": 0},
                "my_ex": {"type": "number", "default": 0},
                "op_ex": {"type": "number", "default": 0},
                "crit_damage": {"type": "number", "default": 150},
                "op_crit_defense": {"type": "number", "default": 0},
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
)

TOOL_MAP: dict[str, dict] = {item["name"]: item for item in TOOL_DEFINITIONS}


class McpStdioServer:
    """Stdlib JSON-RPC 2.0 MCP server over stdio with strict read-only guardrails."""

    def __init__(self, cfg: Config | None = None, stderr: TextIO | None = None) -> None:
        self.cfg = cfg or load_config()
        self.stderr = stderr or sys.stderr
        self.initialized = False

    def _validate_arguments(self, tool_name: str, arguments) -> dict:
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ValueError("tools/call 的 arguments 必须是 JSON 对象。")
        if "yes" in arguments or "--yes" in arguments:
            raise ValueError("安全策略拒绝：MCP 接口严禁传入 yes 确认参数或执行需授权操作。")

        schema = TOOL_MAP[tool_name]["inputSchema"]
        props_spec = schema.get("properties") or {}
        allowed_props = set(props_spec.keys())
        extra = set(arguments.keys()) - allowed_props
        if extra:
            raise ValueError(f"工具 '{tool_name}' 存在未允许的参数：{', '.join(sorted(extra))}")
        required = schema.get("required") or []
        missing = [req for req in required if req not in arguments or arguments[req] in (None, "")]
        if missing:
            raise ValueError(f"工具 '{tool_name}' 缺少必填参数：{', '.join(missing)}")
        for key, val in arguments.items():
            if val is None:
                continue
            expected_type = (props_spec.get(key) or {}).get("type")
            if expected_type == "integer" and (isinstance(val, bool) or not isinstance(val, int)):
                raise ValueError(f"参数 '{key}' 必须是整数。")
            if expected_type == "number" and (isinstance(val, bool) or not isinstance(val, (int, float))):
                raise ValueError(f"参数 '{key}' 必须是数值。")
            if expected_type == "string" and not isinstance(val, str):
                raise ValueError(f"参数 '{key}' 必须是字符串。")
            enum_vals = (props_spec.get(key) or {}).get("enum")
            if enum_vals and val not in enum_vals:
                raise ValueError(f"参数 '{key}' 取值不在允许范围内：{enum_vals}")
        return arguments

    def _dispatch_tool(self, name: str, args: dict) -> dict:
        data_root = self.cfg.data_dir

        if name == "xian_version":
            sdk_info = check_optional_mcp_sdk()
            return {
                "tool_version": __version__,
                "python_version": sys.version.split()[0],
                "mode": "local-mcp-readonly",
                "sdk_info": sdk_info,
                "capabilities": list(TOOL_MAP.keys()),
                "disabled_operations": [
                    "client pull / sync",
                    "capture start / stop",
                    "adb root",
                    "runtime probe",
                    "decompiler download",
                    "cache clean",
                    "arbitrary shell or arbitrary filesystem read",
                ],
            }

        if name == "xian_status_summary":
            from xian_skills.diagnostics.status import build_status, gate_states
            from xian_skills.environment.doctor import doctor
            from xian_skills.storage.warehouse import Warehouse, latest_complete

            report = doctor(self.cfg, probe_devices=False)
            warehouse = Warehouse(data_root)
            decompiler_ok = bool(
                (report.get("decompiler") or {}).get("verified_hash")
                or (report.get("decompiler") or {}).get("usable")
            )
            channels_summary = []
            has_snapshot = False
            for ch in ("official", "zhengdao"):
                snaps = warehouse.list_snapshots(ch) if (data_root / ch).is_dir() else []
                latest = latest_complete(warehouse, ch) if snaps else None
                complete_cnt = sum(1 for s in snaps if s.get("complete"))
                if complete_cnt > 0:
                    has_snapshot = True
                channels_summary.append(
                    {
                        "channel": ch,
                        "snapshot_count": len(snaps),
                        "complete_count": complete_cnt,
                        "latest_version": latest.get("version") if latest else None,
                        "latest_snapshot_id": latest.get("id") if latest else None,
                    }
                )
            st = build_status(report, data_root, clients=[])
            features = gate_states(st["features"], decompiler_ok=decompiler_ok, has_snapshot=has_snapshot)
            return _sanitize_payload(
                {
                    "tool_version": __version__,
                    "mode": "local-mcp-readonly",
                    "python_ok": bool((report.get("python") or {}).get("ok")),
                    "modules": [
                        {"name": m["name"], "ok": m["ok"]} for m in (report.get("modules") or [])
                    ],
                    "channels": channels_summary,
                    "features": features,
                    "note": "此摘要由本地只读 MCP 生成，未连接 ADB 设备，不含账号或抓包数据。",
                },
                data_root,
            )

        if name == "xian_snapshots_list":
            from xian_skills.storage.warehouse import Warehouse

            channel = args["channel"]
            if channel not in {"official", "zhengdao"}:
                raise ValueError("channel 仅允许 'official' 或 'zhengdao'。")
            limit = _validate_int(args.get("limit"), "limit", 1, 100, 20)
            warehouse = Warehouse(data_root)
            snaps = warehouse.list_snapshots(channel) if (data_root / channel).is_dir() else []
            trimmed = [
                {
                    "id": row.get("id"),
                    "version": row.get("version"),
                    "collected_at": row.get("collected_at"),
                    "complete": bool(row.get("complete")),
                    "file_count": row.get("files") if isinstance(row.get("files"), int) else len(row.get("files") or []),
                }
                for row in snaps[:limit]
            ]
            return {"channel": channel, "total": len(snaps), "snapshots": trimmed}

        if name == "xian_catalog_query":
            from xian_skills.query.ask import ask, load_catalog

            query = str(args["query"]).strip()
            if not query or len(query) > 200:
                raise ValueError("query 必须为 1..200 字符的非空字符串。")
            limit = _validate_int(args.get("limit"), "limit", 1, 100, 25)
            cat_dir = _resolve_warehouse_subpath(
                data_root,
                args["catalog_subpath"],
                expect_dir=True,
                allowed_roots=frozenset({"indexes"}),
            )
            result = ask(load_catalog(cat_dir), query, limit=limit)
            return _sanitize_payload(result, data_root)

        if name == "xian_table_query":
            from xian_skills.query.ask import link_id as run_link_id
            from xian_skills.query.engine import query_table

            limit = _validate_int(args.get("limit"), "limit", 1, 100, 25)
            link_val = str(args.get("link_id") or "").strip()
            if link_val:
                tdir_sub = args.get("tables_dir_subpath") or ""
                if not tdir_sub:
                    raise ValueError("使用 link_id 查询时必须提供 tables_dir_subpath。")
                tdir = _resolve_warehouse_subpath(
                    data_root,
                    tdir_sub,
                    expect_dir=True,
                    allowed_roots=frozenset({"lua", "indexes", "official", "zhengdao"}),
                )
                mode = args.get("link_mode") or "semantic"
                if mode not in {"all", "semantic"}:
                    raise ValueError("link_mode 仅支持 'all' 或 'semantic'。")
                res = run_link_id(tdir, link_val, {}, limit=limit, mode=mode)
                return _sanitize_payload(res, data_root)

            tbl_sub = args.get("table_subpath") or ""
            if not tbl_sub:
                raise ValueError("请提供 table_subpath 查询单张表，或提供 link_id + tables_dir_subpath 进行跨表查询。")
            tbl_file = _resolve_warehouse_subpath(
                data_root,
                tbl_sub,
                expect_file=True,
                allowed_roots=frozenset({"lua", "indexes", "official", "zhengdao"}),
            )
            if tbl_file.suffix.lower() != ".json":
                raise ValueError("仅允许查询导出的 .json 配置表文件。")
            op = args.get("op") or None
            if op and op not in {"eq", "ne", "gt", "ge", "lt", "le", "contains"}:
                raise ValueError("不支持的筛选操作符 op。")
            res = query_table(
                tbl_file,
                args.get("field") or None,
                op,
                args.get("value") if "value" in args else None,
                limit=limit,
            )
            return _sanitize_payload(res, data_root)

        if name == "xian_research_pvp_calc":
            from xian_skills.research.pvp import evaluate

            values = {
                "hitrate": _validate_number(args.get("hitrate"), "hitrate", 0.0),
                "dodge": _validate_number(args.get("dodge"), "dodge", 0.0),
                "crit": _validate_number(args.get("crit"), "crit", 0.0),
                "crit_resist": _validate_number(args.get("crit_resist"), "crit_resist", 0.0),
                "my_dim": _validate_number(args.get("my_dim"), "my_dim", 0.0),
                "op_dim": _validate_number(args.get("op_dim"), "op_dim", 0.0),
                "my_ex": _validate_number(args.get("my_ex"), "my_ex", 0.0),
                "op_ex": _validate_number(args.get("op_ex"), "op_ex", 0.0),
                "crit_damage": _validate_number(args.get("crit_damage"), "crit_damage", 150.0),
                "op_crit_defense": _validate_number(args.get("op_crit_defense"), "op_crit_defense", 0.0),
            }
            return _sanitize_payload(evaluate(values), data_root)

        raise KeyError(name)

    def handle_message(self, message: object) -> dict | None:
        """Process a parsed JSON-RPC 2.0 request/notification and return response dict (or None)."""
        if not isinstance(message, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: message must be a JSON object."},
            }

        has_id = "id" in message
        req_id = message.get("id")
        if message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return {
                "jsonrpc": "2.0",
                "id": req_id if has_id else None,
                "error": {"code": -32600, "message": "Invalid Request: requires jsonrpc='2.0' and string method."},
            }

        method = message["method"]
        params = message.get("params", {})

        # JSON-RPC notifications (no "id" member) must not produce a response
        if not has_id:
            if method == "notifications/initialized":
                self.initialized = True
            return None

        if params is not None and not isinstance(params, dict):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid params: params must be an object."},
            }
        params = params or {}

        if method == "initialize":
            requested_version = str(params.get("protocolVersion") or DEFAULT_PROTOCOL)
            negotiated = requested_version if requested_version in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
            self.initialized = True
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": negotiated,
                    "capabilities": {
                        "tools": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": "xian-skills",
                        "version": __version__,
                    },
                    "instructions": SERVER_INSTRUCTIONS,
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": list(TOOL_DEFINITIONS)}}

        if method == "tools/call":
            tool_name = params.get("name")
            if not isinstance(tool_name, str) or not tool_name:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params: missing tool name."},
                }
            if tool_name in FORBIDDEN_TOOL_NAMES or tool_name not in TOOL_MAP:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32602,
                        "message": f"Unknown or forbidden tool '{tool_name}'. Only safe read-only xian_* tools are exposed.",
                    },
                }
            try:
                validated_args = self._validate_arguments(tool_name, params.get("arguments"))
            except ValueError as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32602,
                        "message": _sanitize_text(str(exc), self.cfg.data_dir),
                    },
                }

            try:
                with contextlib.redirect_stdout(self.stderr):
                    payload = self._dispatch_tool(tool_name, validated_args)
                text = json.dumps(payload, ensure_ascii=False, indent=2)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "structuredContent": payload,
                        "isError": False,
                    },
                }
            except (XianError, ValueError) as exc:
                safe_msg = _sanitize_text(str(exc), self.cfg.data_dir)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": safe_msg}, ensure_ascii=False)}],
                        "isError": True,
                    },
                }
            except Exception as exc:
                safe_msg = _sanitize_text(f"Internal tool execution error ({type(exc).__name__})", self.cfg.data_dir)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": safe_msg},
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_streams(self, stdin_bin: BinaryIO, stdout_bin: BinaryIO) -> int:
        """Serve MCP stdio supporting standard newline-delimited JSON and Content-Length framing."""
        while True:
            first_line = stdin_bin.readline()
            if not first_line:
                break
            stripped = first_line.strip()
            if not stripped:
                continue

            use_content_length = False
            if stripped.lower().startswith(b"content-length:"):
                use_content_length = True
                try:
                    length = int(stripped.split(b":", 1)[1].strip())
                except ValueError:
                    resp = {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "Parse error: invalid Content-Length header."},
                    }
                    _write_frame(stdout_bin, resp, content_length=True)
                    continue
                # Consume remaining headers up to empty line
                while True:
                    hdr = stdin_bin.readline()
                    if not hdr or hdr in (b"\r\n", b"\n"):
                        break
                raw_body = stdin_bin.read(length)
            else:
                raw_body = stripped

            try:
                decoded = raw_body.decode("utf-8")
                parsed = json.loads(decoded)
            except (UnicodeDecodeError, json.JSONDecodeError):
                resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error: invalid UTF-8 JSON."},
                }
                _write_frame(stdout_bin, resp, content_length=use_content_length)
                continue

            if isinstance(parsed, list):
                if not parsed:
                    resp = {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid Request: empty batch."},
                    }
                    _write_frame(stdout_bin, resp, content_length=use_content_length)
                    continue
                batch_out = []
                for item in parsed:
                    out = self.handle_message(item)
                    if out is not None:
                        batch_out.append(out)
                if batch_out:
                    _write_frame(stdout_bin, batch_out, content_length=use_content_length)
                continue

            response = self.handle_message(parsed)
            if response is not None:
                _write_frame(stdout_bin, response, content_length=use_content_length)
        return 0


def _write_frame(stdout_bin: BinaryIO, payload: dict | list, *, content_length: bool = False) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if content_length:
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stdout_bin.write(header + encoded)
    else:
        stdout_bin.write(encoded + b"\n")
    stdout_bin.flush()


def run_stdio_server(cfg: Config | None = None) -> int:
    stdin_bin = getattr(sys.stdin, "buffer", None)
    stdout_bin = getattr(sys.stdout, "buffer", None)
    if stdin_bin is None or stdout_bin is None:
        raw_in = io.BytesIO(sys.stdin.read().encode("utf-8"))
        raw_out = io.BytesIO()
        server = McpStdioServer(cfg=cfg)
        code = server.serve_streams(raw_in, raw_out)
        sys.stdout.write(raw_out.getvalue().decode("utf-8"))
        sys.stdout.flush()
        return code
    server = McpStdioServer(cfg=cfg)
    return server.serve_streams(stdin_bin, stdout_bin)
