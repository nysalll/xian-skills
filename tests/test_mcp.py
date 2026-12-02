"""Protocol, security guardrail, stdout hygiene, and config merger tests for local MCP."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xian_skills.config.model import Config, default_document
from xian_skills.errors import XianError
from xian_skills.mcp.config_helper import apply_claude_desktop_config
from xian_skills.mcp.server import McpStdioServer, _sanitize_text
from xian_skills.query.ask import build_catalog
from xian_skills.storage.warehouse import Warehouse


def _run_jsonrpc_session(server: McpStdioServer, messages: list[dict], *, content_length: bool = False) -> list[dict]:
    in_buf = io.BytesIO()
    for msg in messages:
        raw = json.dumps(msg, ensure_ascii=False).encode("utf-8")
        if content_length:
            in_buf.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
        else:
            in_buf.write(raw + b"\n")
    in_buf.seek(0)
    out_buf = io.BytesIO()
    server.serve_streams(in_buf, out_buf)
    out_bytes = out_buf.getvalue()
    if not content_length:
        return [json.loads(line.decode("utf-8")) for line in out_bytes.splitlines() if line.strip()]

    # Parse Content-Length framed responses
    responses: list[dict] = []
    reader = io.BytesIO(out_bytes)
    while True:
        hdr = reader.readline()
        if not hdr:
            break
        if hdr.lower().startswith(b"content-length:"):
            size = int(hdr.split(b":", 1)[1].strip())
            reader.readline()  # blank line
            body = reader.read(size)
            responses.append(json.loads(body.decode("utf-8")))
    return responses


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self._orig_env = os.environ.copy()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.user_home = self.root / "secret_player_user"
        self.app_home = self.user_home / ".xian-skills"
        self.data_dir = self.app_home / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        os.environ["USERPROFILE"] = str(self.user_home)
        os.environ["HOME"] = str(self.user_home)
        os.environ["XIAN_HOME"] = str(self.app_home)
        os.environ["XIAN_DATA"] = str(self.data_dir)

        # Populate synthetic warehouse data (snapshot + exported table + catalog + private capture)
        wh = Warehouse(self.data_dir)
        wh.ensure()
        wh.commit_snapshot(
            "official",
            "1.0.26110401__20261108T000000Z",
            {
                "version": "1.0.26110401",
                "collected_at": "20261108T000000Z",
                "complete": True,
                "incomplete": False,
                "files": [{"rel": "version.txt", "sha256": "abc", "size": 10}],
            },
        )
        tables_dir = self.data_dir / "lua" / "official_tables"
        tables_dir.mkdir(parents=True)
        (tables_dir / "item.lua.json").write_text(
            json.dumps(
                {
                    "data": {
                        "400035": {"class_id": 400035, "name": "青铜丹房", "quality": "purple", "icon": 400035}
                    }
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        build_catalog(
            tables_dir,
            self.data_dir / "indexes" / "official_cat",
            {"channel": "official", "version": "1.0.26110401", "snapshot": "1.0.26110401__20261108T000000Z"},
        )
        # Sensitive capture directory that MCP must NEVER read
        cap_dir = self.data_dir / "captures" / "s1"
        cap_dir.mkdir(parents=True)
        (cap_dir / "cap.jsonl").write_text('{"msg":["login",{"token":"topsecret"}]}\n', encoding="utf-8")

        doc = default_document()
        doc["data_dir"] = str(self.data_dir)
        self.cfg = Config(path=self.app_home / "config.json", data=doc)
        self.stderr_capture = io.StringIO()
        self.server = McpStdioServer(cfg=self.cfg, stderr=self.stderr_capture)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._orig_env)
        self.tmp.cleanup()

    def test_handshake_tools_list_and_valid_readonly_calls(self):
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "xian_version", "arguments": {}}},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "xian_snapshots_list", "arguments": {"channel": "official"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "xian_catalog_query",
                    "arguments": {"catalog_subpath": "indexes/official_cat", "query": "青铜丹房"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "xian_table_query",
                    "arguments": {
                        "table_subpath": "lua/official_tables/item.lua.json",
                        "field": "quality",
                        "op": "eq",
                        "value": "purple",
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "xian_research_pvp_calc",
                    "arguments": {"hitrate": 500000, "dodge": 400000},
                },
            },
        ]
        resps = _run_jsonrpc_session(self.server, msgs)
        # Notification must NOT produce a response -> 7 responses for 7 requests
        self.assertEqual([r["id"] for r in resps], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(resps[0]["result"]["protocolVersion"], "2025-03-26")

        tools = resps[1]["result"]["tools"]
        self.assertGreaterEqual(len(tools), 6)
        for tool in tools:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["annotations"]["destructiveHint"])

        snaps_payload = resps[3]["result"]["structuredContent"]
        self.assertEqual(snaps_payload["total"], 1)
        self.assertEqual(snaps_payload["snapshots"][0]["version"], "1.0.26110401")

        cat_payload = resps[4]["result"]["structuredContent"]
        self.assertEqual(cat_payload["name_hits"][0]["value"], "青铜丹房")

        tbl_payload = resps[5]["result"]["structuredContent"]
        self.assertEqual(tbl_payload["hits"][0]["id"], "400035")

        pvp_payload = resps[6]["result"]["structuredContent"]
        self.assertIn("limitation", pvp_payload)

    def test_content_length_framing_and_missing_external_sdk_graceful_behavior(self):
        with patch("importlib.util.find_spec", return_value=None):
            resps = _run_jsonrpc_session(
                self.server,
                [
                    {"jsonrpc": "2.0", "id": 10, "method": "ping"},
                    {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "xian_version"}},
                ],
                content_length=True,
            )
        self.assertEqual(len(resps), 2)
        ver_info = resps[1]["result"]["structuredContent"]
        self.assertFalse(ver_info["sdk_info"]["external_sdk_installed"])
        self.assertEqual(ver_info["mode"], "local-mcp-readonly")

    def test_rejects_dangerous_tools_yes_bypass_and_path_traversal(self):
        forbidden_calls = [
            {"name": "shell", "arguments": {"cmd": "whoami"}},
            {"name": "capture_start", "arguments": {"session": "x", "yes": True}},
            {"name": "client_sync", "arguments": {"channel": "official", "yes": True}},
            {"name": "runtime_probe", "arguments": {"pid": 123, "yes": True}},
            {"name": "xian_version", "arguments": {"yes": True}},
            {"name": "xian_version", "arguments": {"unexpected": 1}},
            {"name": "xian_snapshots_list", "arguments": {"channel": "official", "limit": True}},
        ]
        for idx, call_params in enumerate(forbidden_calls, start=100):
            resp = self.server.handle_message({"jsonrpc": "2.0", "id": idx, "method": "tools/call", "params": call_params})
            self.assertIn("error", resp, f"Expected JSON-RPC error for {call_params}")
            self.assertEqual(resp["error"]["code"], -32602)

        # Path boundary attacks inside xian_table_query / xian_catalog_query
        bad_paths = [
            {"table_subpath": str(self.app_home / "config.json")},
            {"table_subpath": "../../config.json"},
            {"table_subpath": "captures/s1/cap.jsonl"},
            {"table_subpath": "blobs/aa/bb"},
        ]
        for idx, bad_arg in enumerate(bad_paths, start=200):
            resp = self.server.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": "xian_table_query", "arguments": bad_arg},
                }
            )
            is_rejected = ("error" in resp) or resp.get("result", {}).get("isError") is True
            self.assertTrue(is_rejected, f"Path boundary should block {bad_arg}")
            raw_resp_str = json.dumps(resp, ensure_ascii=False)
            self.assertNotIn("secret_player_user", raw_resp_str, "Error output must redact real user home path")
            self.assertNotIn("topsecret", raw_resp_str)

    def test_stdout_never_polluted_by_debug_prints(self):
        orig_dispatch = self.server._dispatch_tool

        def noisy_dispatch(name: str, args: dict) -> dict:
            print("NOISY DEBUG LINE TO STDOUT")
            return orig_dispatch(name, args)

        with patch.object(self.server, "_dispatch_tool", side_effect=noisy_dispatch):
            resps = _run_jsonrpc_session(
                self.server,
                [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "xian_status_summary"}}],
            )
        self.assertEqual(len(resps), 1)
        self.assertIn("NOISY DEBUG LINE TO STDOUT", self.stderr_capture.getvalue())
        raw_summary = json.dumps(resps[0], ensure_ascii=False)
        self.assertNotIn("secret_player_user", raw_summary)

    def test_path_redaction_is_case_insensitive(self):
        leaked = str(self.user_home).swapcase() + "\\AppData\\secret"
        cleaned = _sanitize_text(leaked, self.data_dir)
        self.assertNotIn("secret_player_user", cleaned.lower())
        self.assertIn("<USER_HOME>", cleaned)


class ClaudeDesktopConfigHelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.user_home = self.root / "user"
        self.appdata = self.user_home / "AppData" / "Roaming"
        self.localappdata = self.user_home / "AppData" / "Local"
        self.app_home = self.root / "xian_home"
        for d in (self.user_home, self.appdata, self.localappdata, self.app_home):
            d.mkdir(parents=True, exist_ok=True)
        self.env = {
            "APPDATA": str(self.appdata),
            "LOCALAPPDATA": str(self.localappdata),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_and_idempotent_merge_preserving_other_servers(self):
        cfg_path = self.appdata / "Claude" / "claude_desktop_config.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        initial = {
            "preferences": {"theme": "dark"},
            "mcpServers": {
                "other-server": {"command": "node", "args": ["server.js"]},
            },
        }
        cfg_path.write_text(json.dumps(initial), encoding="utf-8")

        # Simulate MSIX folder presence to verify warning detection
        msix_dir = self.localappdata / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude"
        msix_dir.mkdir(parents=True, exist_ok=True)

        preview = apply_claude_desktop_config(
            write=False,
            app_home=self.app_home,
            backup_root=self.app_home / "backup",
            env=self.env,
            user_home=self.user_home,
        )
        self.assertEqual(preview["status"], "preview-only")
        self.assertFalse(preview["written"])
        self.assertTrue(preview["msix_redirected_paths"])
        self.assertNotIn("xian-skills", json.loads(cfg_path.read_text(encoding="utf-8"))["mcpServers"])

        applied = apply_claude_desktop_config(
            write=True,
            app_home=self.app_home,
            backup_root=self.app_home / "backup",
            env=self.env,
            user_home=self.user_home,
        )
        self.assertEqual(applied["status"], "updated")
        self.assertTrue(applied["written"])
        self.assertTrue(Path(applied["backup_path"]).is_file())

        merged = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(merged["preferences"], {"theme": "dark"})
        self.assertIn("other-server", merged["mcpServers"])
        self.assertIn("xian-skills", merged["mcpServers"])
        self.assertEqual(merged["mcpServers"]["xian-skills"]["args"][-1], "mcp-serve")

        # Second write is idempotent ('unchanged')
        second = apply_claude_desktop_config(
            write=True,
            app_home=self.app_home,
            backup_root=self.app_home / "backup",
            env=self.env,
            user_home=self.user_home,
        )
        self.assertEqual(second["status"], "unchanged")

        # Malformed existing JSON must never be overwritten
        broken = self.root / "broken_claude_config.json"
        broken.write_text("{broken json", encoding="utf-8")
        with self.assertRaises(XianError):
            apply_claude_desktop_config(config_file=broken, write=True, app_home=self.app_home)


if __name__ == "__main__":
    unittest.main()
