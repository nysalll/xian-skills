"""Comprehensive tests for the authoritative 18-platform registry and lightweight client detection."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xian_skills.cli.main import main
from xian_skills.errors import XianError
from xian_skills.install.apply import PLATFORMS
from xian_skills.install.registry import (
    ALIAS_TO_ID,
    LEGACY_PLATFORM_IDS,
    PLATFORM_SPECS,
    REGISTRY,
    VALID_DEFAULT_POLICIES,
    VALID_INTEGRATION_MODES,
    VALID_SCOPES,
    detect_all_platforms,
    detect_platform,
    get_platform_spec,
    parse_platform_selection,
)

EXPECTED_18_PLATFORMS = {
    "qoder",
    "qoder-cn",
    "lingma",
    "qwen-code",
    "trae",
    "trae-cn",
    "doubao-work",
    "codebuddy",
    "workbuddy",
    "zcode",
    "kimi-code",
    "gemini-cli",
    "antigravity",
    "codex",
    "claude-code",
    "claude-desktop",
    "cursor",
    "kiro",
}


class PlatformRegistryTests(unittest.TestCase):
    def test_registry_covers_all_required_platforms_and_keeps_legacy_ids(self):
        ids = [spec.id for spec in PLATFORM_SPECS]
        self.assertEqual(len(ids), len(set(ids)), "Platform IDs must be unique")
        self.assertGreaterEqual(len(ids), 18)
        self.assertEqual(set(ids), EXPECTED_18_PLATFORMS)
        for legacy_id in LEGACY_PLATFORM_IDS:
            self.assertIn(legacy_id, REGISTRY)
            self.assertIn(legacy_id, PLATFORMS)

    def test_aliases_are_unique_and_non_conflicting(self):
        seen_aliases: dict[str, str] = {}
        reserved = {"auto", "all"}
        for spec in PLATFORM_SPECS:
            self.assertNotIn(spec.id.lower(), reserved)
            for alias in spec.aliases:
                low = alias.lower()
                self.assertNotIn(low, reserved)
                self.assertNotIn(low, REGISTRY, f"Alias {alias} collides with canonical ID")
                self.assertNotIn(low, seen_aliases, f"Duplicate alias {alias}")
                seen_aliases[low] = spec.id
                self.assertEqual(get_platform_spec(alias).id, spec.id)
        self.assertEqual(len(ALIAS_TO_ID), len(PLATFORM_SPECS) + len(seen_aliases))

    def test_platform_metadata_and_path_declarations_are_valid(self):
        for spec in PLATFORM_SPECS:
            with self.subTest(platform=spec.id):
                self.assertTrue(spec.title.strip())
                self.assertTrue(spec.vendor.strip())
                self.assertTrue(spec.docs.startswith("https://"), f"{spec.id} missing https docs URL")
                self.assertTrue(spec.survey_date)
                self.assertTrue(spec.integration_modes)
                self.assertTrue(set(spec.integration_modes).issubset(VALID_INTEGRATION_MODES))
                self.assertTrue(spec.supported_scopes)
                self.assertTrue(set(spec.supported_scopes).issubset(VALID_SCOPES))
                self.assertIn(spec.default_install_policy, VALID_DEFAULT_POLICIES)

                all_rel_paths = (
                    list(spec.project_dirs)
                    + list(spec.user_dirs)
                    + list(spec.shared_dirs)
                    + list(spec.legacy_dirs)
                    + list(spec.preferred_project_dirs)
                    + list(spec.preferred_user_dirs)
                )
                for rel in all_rel_paths:
                    self.assertFalse(Path(rel).is_absolute(), f"Absolute path in {spec.id}: {rel}")
                    self.assertNotIn("..", rel.replace("\\", "/").split("/"))

                if "project" in spec.supported_scopes:
                    self.assertTrue(spec.preferred_project_dirs)
                if "user" in spec.supported_scopes:
                    self.assertTrue(spec.preferred_user_dirs)
                if "zip" in spec.supported_scopes:
                    self.assertTrue(spec.zip_layouts)

                # Legacy view compatibility check
                legacy = PLATFORMS[spec.id]
                for required_key in ("title", "user", "project", "local_exec", "docs", "note"):
                    self.assertIn(required_key, legacy)

    def test_domestic_vs_international_directory_separation(self):
        # Qoder vs Qoder CN
        self.assertEqual(REGISTRY["qoder"].preferred_user_dirs, (".qoder/skills",))
        self.assertEqual(REGISTRY["qoder-cn"].preferred_user_dirs, (".qoder-cn/skills",))
        self.assertEqual(REGISTRY["qoder"].preferred_project_dirs, (".qoder/skills",))
        self.assertEqual(REGISTRY["qoder-cn"].preferred_project_dirs, (".qoder/skills",))

        # TRAE vs TRAE CN
        self.assertEqual(REGISTRY["trae"].preferred_user_dirs, (".trae/skills",))
        self.assertEqual(REGISTRY["trae-cn"].preferred_user_dirs, (".trae-cn/skills",))
        self.assertEqual(REGISTRY["trae"].preferred_project_dirs, (".trae/skills",))
        self.assertEqual(REGISTRY["trae-cn"].preferred_project_dirs, (".trae/skills",))

        # WorkBuddy vs CodeBuddy strict separation
        self.assertEqual(REGISTRY["workbuddy"].preferred_user_dirs, (".workbuddy/skills",))
        self.assertEqual(REGISTRY["workbuddy"].preferred_project_dirs, (".workbuddy/skills",))
        self.assertEqual(REGISTRY["codebuddy"].preferred_user_dirs, (".codebuddy/skills",))
        self.assertEqual(REGISTRY["codebuddy"].preferred_project_dirs, (".codebuddy/skills",))

        # Antigravity official modern paths (not .agent/skills)
        self.assertEqual(REGISTRY["antigravity"].preferred_project_dirs, (".agents/skills",))
        self.assertEqual(REGISTRY["antigravity"].preferred_user_dirs, (".gemini/config/skills",))
        self.assertNotIn(".agent/skills", REGISTRY["antigravity"].preferred_project_dirs)

    def test_unknown_platform_raises_clear_error(self):
        with self.assertRaises(XianError) as ctx:
            get_platform_spec("not-a-real-agent")
        self.assertIn("未知平台", str(ctx.exception))
        self.assertIn("qoder", str(ctx.exception))
        self.assertIn("claude-desktop", str(ctx.exception))


class ClientDetectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.user_home = self.root / "user_home"
        self.xian_home = self.root / "custom_xian_home"
        self.appdata = self.user_home / "AppData" / "Roaming"
        self.localappdata = self.user_home / "AppData" / "Local"
        self.project = self.root / "workspace"
        for folder in (self.user_home, self.xian_home, self.appdata, self.localappdata, self.project):
            folder.mkdir(parents=True, exist_ok=True)
        self.base_env = {
            "USERPROFILE": str(self.user_home),
            "HOME": str(self.user_home),
            "APPDATA": str(self.appdata),
            "LOCALAPPDATA": str(self.localappdata),
            "XIAN_HOME": str(self.xian_home),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_environment_detects_nothing(self):
        all_det = detect_all_platforms(
            user_home=self.user_home,
            project=self.project,
            env=self.base_env,
            which_fn=lambda _cmd: None,
        )
        for pid, det in all_det.items():
            self.assertFalse(det["detected"], f"{pid} falsely detected in clean env: {det}")
            self.assertEqual(det["status"], "not-detected")

    def test_residual_xian_skills_alone_do_not_count_as_installed_client(self):
        residual = self.user_home / ".qoder" / "skills" / "xian"
        residual.mkdir(parents=True)
        (residual / "SKILL.md").write_text("---\nname: xian\ndescription: x\n---\n", encoding="utf-8")

        det = detect_platform(
            "qoder",
            user_home=self.user_home,
            project=self.project,
            env=self.base_env,
            which_fn=lambda _cmd: None,
        )
        self.assertFalse(det["detected"])
        self.assertEqual(det["status"], "residual-skills-only")

        # Once genuine client config file exists, detection turns positive
        (self.user_home / ".qoder" / "settings.json").write_text("{}", encoding="utf-8")
        det_after = detect_platform(
            "qoder",
            user_home=self.user_home,
            project=self.project,
            env=self.base_env,
            which_fn=lambda _cmd: None,
        )
        self.assertTrue(det_after["detected"])
        self.assertEqual(det_after["status"], "detected")

    def test_international_and_domestic_editions_detected_independently(self):
        (self.appdata / "Qoder").mkdir(parents=True)
        (self.appdata / "Qoder CN").mkdir(parents=True)
        (self.appdata / "Trae").mkdir(parents=True)
        (self.user_home / ".trae-cn" / "skill-config.json").parent.mkdir(parents=True)
        (self.user_home / ".trae-cn" / "skill-config.json").write_text("{}", encoding="utf-8")

        all_det = detect_all_platforms(
            user_home=self.user_home,
            project=self.project,
            env=self.base_env,
            which_fn=lambda _cmd: None,
        )
        for pid in ("qoder", "qoder-cn", "trae", "trae-cn"):
            self.assertTrue(all_det[pid]["detected"], f"Expected {pid} to be detected")
        self.assertFalse(all_det["zcode"]["detected"])

    def test_env_var_overrides_and_unknown_state(self):
        custom_claude = self.root / "my_claude_cfg"
        custom_claude.mkdir()
        (custom_claude / "settings.json").write_text("{}", encoding="utf-8")

        custom_kimi = self.root / "my_kimi_home"
        custom_kimi.mkdir()
        (custom_kimi / "config.toml").write_text("", encoding="utf-8")

        env = dict(self.base_env)
        env["CLAUDE_CONFIG_DIR"] = str(custom_claude)
        env["KIMI_CODE_HOME"] = str(custom_kimi)
        env["GEMINI_CLI_HOME"] = str(self.root / "nonexistent_gemini_dir")

        self.assertEqual(
            REGISTRY["claude-code"].resolve_user_targets(self.user_home, env=env),
            [custom_claude / "skills"],
        )
        self.assertEqual(
            REGISTRY["kimi-code"].resolve_user_targets(self.user_home, env=env),
            [custom_kimi / "skills"],
        )
        self.assertEqual(
            REGISTRY["gemini-cli"].resolve_user_targets(self.user_home, env=env),
            [Path(env["GEMINI_CLI_HOME"]) / "skills"],
        )

        det_claude = detect_platform("claude-code", user_home=self.user_home, env=env, which_fn=lambda _: None)
        self.assertTrue(det_claude["detected"])

        det_gemini = detect_platform("gemini-cli", user_home=self.user_home, env=env, which_fn=lambda _: None)
        self.assertFalse(det_gemini["detected"])
        self.assertEqual(det_gemini["status"], "detected-unknown")

    def test_auto_platform_selection_avoids_polluting_clean_home(self):
        sel_user = parse_platform_selection(
            "",
            user_home=self.user_home,
            project=None,
            install_user=True,
            env=self.base_env,
            which_fn=lambda _: None,
        )
        self.assertEqual(sel_user["selected"], ["codex"])
        self.assertTrue(sel_user["fallback_shared_only"])

        # Detect ZCode and Gemini CLI -> auto user install selects only those two
        (self.user_home / ".zcode" / "cli").mkdir(parents=True)
        (self.user_home / ".zcode" / "cli" / "config.json").write_text("{}", encoding="utf-8")
        sel_detected = parse_platform_selection(
            "auto",
            user_home=self.user_home,
            project=None,
            install_user=True,
            env=self.base_env,
            which_fn=lambda cmd: "C:\\bin\\gemini.cmd" if cmd == "gemini" else None,
        )
        self.assertEqual(set(sel_detected["selected"]), {"zcode", "gemini-cli"})
        self.assertFalse(sel_detected["fallback_shared_only"])

    def test_platforms_cli_json_and_filter(self):
        with patch.dict(os.environ, self.base_env, clear=False):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["platforms", "--platform", "qoder,trae_cn", "--detect", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(set(parsed.keys()), {"qoder", "trae-cn"})
            self.assertIn("detection", parsed["qoder"])


if __name__ == "__main__":
    unittest.main()
