"""Run the repository tests and record only the results that actually ran."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path

# A successful suite can still contain skipped tests (e.g. optional dependencies).
CHECKS = {
    "test_help_confirm_and_doctor": ("environment",),
    "test_demo_matches_persistent_workflow": ("player",),
    "test_sync_unreadable_scoped_storage_marks_incomplete_and_fails_honestly": ("client_sync",),
    "test_dual_arch_unpack_hotfix_script_override_and_lua32_delta": ("lua_decode",),
    "test_table_index_query": ("lua_tables", "query"),
    "test_cli_charges_only_new_levels_and_replaces_node": ("training",),
    "test_suffix_drift_pairing_and_partn_shard_merge_eliminates_false_positives": ("channel_diff",),
    "test_frame_and_uplink": ("protocol", "uplink"),
    "test_extract_combat_battles_splits_and_masks_hex_rids": ("logs",),
    "test_usm_header": ("assets_media",),
    "test_pvp_and_mijing_math": ("mijing", "pvp"),
    "test_events_and_update_report": ("events", "update_report"),
}


class _ChecksResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.checked = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.checked.update(CHECKS.get(test.id().rsplit(".", 1)[-1], ()))


def find_tests() -> Path | None:
    candidates = []
    env = os.environ.get("XIAN_ROOT")
    if env:
        candidates.append(Path(env))
    candidates.append(Path.cwd())
    candidates.extend(Path.cwd().parents)
    candidates.extend(Path(__file__).resolve().parents)
    seen = set()
    for parent in candidates:
        parent = Path(parent)
        if parent in seen:
            continue
        seen.add(parent)
        candidate = parent / "tests"
        marker = parent / "pyproject.toml"
        if marker.is_file() and candidate.is_dir() and "xian-skills" in marker.read_text(encoding="utf-8"):
            return candidate
    return None


def run_suite() -> dict:
    tests = find_tests()
    if tests is None:
        return {"ok": False, "error": "当前安装方式没有带上 tests 目录，不能把功能标成已测试。"}
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(tests))
    # Some CLI tests print JSON. Keep verify --json a single JSON document.
    with redirect_stdout(io.StringIO()):
        result = unittest.TextTestRunner(stream=stream, resultclass=_ChecksResult).run(suite)
    return {
        "ok": result.wasSuccessful() and result.testsRun > len(result.skipped),
        "ran": result.testsRun,
        "skipped": len(result.skipped),
        "checked": sorted(result.checked),
        "failures": len(result.failures),
        "errors": len(result.errors),
        "tests": str(tests),
        "log_tail": stream.getvalue()[-3000:],
    }


def record_suite(data_dir: Path, result: dict) -> dict:
    from xian_skills.diagnostics.status import load_caps, save_cap

    previous = load_caps(data_dir)
    if result.get("ok"):
        for feature in result.get("checked", []):
            state = previous.get(feature, {}).get("state")
            if state not in {"verified", "unsupported"} and (state != "failed" or feature == "environment"):
                save_cap(data_dir, feature, "basic_tested", "相关合成测试通过")
    return result
