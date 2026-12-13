"""Tests for multi-platform installation, shared path deduplication, dry-run, ZIPs, and XIAN_HOME scoping."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from xian_skills.cli.main import main
from xian_skills.errors import XianError
from xian_skills.install import apply as apply_mod
from xian_skills.install.apply import install_skills, make_zip, skills_source
from xian_skills.install.registry import KNOWN_SKILL_NAMES, PLATFORM_SPECS


class InstallAndDedupeTests(unittest.TestCase):
    def setUp(self):
        self._orig_env = os.environ.copy()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.user_home = self.root / "isolated_user"
        self.app_home = self.root / "isolated_xian_home"
        self.custom_data = self.root / "another_drive_sim" / "game_warehouse"
        self.project = self.root / "sample_project"
        for d in (self.user_home, self.app_home, self.custom_data, self.project):
            d.mkdir(parents=True, exist_ok=True)

        os.environ["USERPROFILE"] = str(self.user_home)
        os.environ["HOME"] = str(self.user_home)
        os.environ["APPDATA"] = str(self.user_home / "AppData" / "Roaming")
        os.environ["LOCALAPPDATA"] = str(self.user_home / "AppData" / "Local")
        os.environ["XIAN_HOME"] = str(self.app_home)
        os.environ["XIAN_DATA"] = str(self.custom_data)
        self.source = skills_source()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._orig_env)
        self.tmp.cleanup()

    def test_check_compares_scopes_without_writing_then_force_repairs(self):
        def check(code):
            output = io.StringIO()
            with redirect_stdout(output):
                actual = main(["install", "--project", str(self.project), "--user",
                               "--platform", "cursor", "--check", "--json"])
            self.assertEqual(actual, code, output.getvalue())
            return json.loads(output.getvalue())

        self.assertEqual({row["state"] for row in check(3)["differences"]}, {"missing"})
        self.assertFalse((self.project / ".cursor").exists())
        backup = self.app_home / "backup"
        install_skills(self.source, self.user_home, self.project, ["cursor"], backup_root=backup)
        self.assertTrue(check(0)["ok"])
        changed = self.user_home / ".cursor" / "skills" / "xian" / "references" / "workflow.md"
        changed.write_text("local customization", encoding="utf-8")
        diff = check(3)["differences"]
        self.assertEqual(len(diff), 1)
        self.assertEqual((diff[0]["scope"], diff[0]["state"]), ("user", "different"))
        self.assertEqual(changed.read_text(encoding="utf-8"), "local customization")
        self.assertFalse((self.app_home / "install.json").exists())
        self.assertFalse(backup.exists())
        install_skills(self.source, self.user_home, self.project, ["cursor"], force=True, backup_root=backup)
        self.assertTrue(check(0)["ok"])
        self.assertTrue((backup / "manifest.jsonl").is_file())

    def test_every_directory_platform_project_and_user_install(self):
        dir_specs = [spec for spec in PLATFORM_SPECS if "project" in spec.supported_scopes]
        self.assertEqual(len(dir_specs), 16)

        for spec in dir_specs:
            with self.subTest(platform=spec.id):
                p_home = self.root / f"u_{spec.id}"
                p_proj = self.root / f"p_{spec.id}"
                p_bkp = self.root / f"b_{spec.id}"
                p_dist = self.root / f"d_{spec.id}"
                p_home.mkdir()
                p_proj.mkdir()

                # Pre-seed a third-party skill (including one starting with 'xian-') to verify non-interference
                for rel in spec.preferred_project_dirs:
                    tp = p_proj / rel / "xian-third-party-custom"
                    tp.mkdir(parents=True, exist_ok=True)
                    (tp / "SKILL.md").write_text("custom", encoding="utf-8")

                res = install_skills(
                    self.source,
                    p_home,
                    p_proj,
                    [spec.id],
                    force=False,
                    backup_root=p_bkp,
                    install_user=True,
                    dist_root=p_dist,
                    env={},
                )
                self.assertFalse(res["invocation_verified"])

                for rel in spec.preferred_project_dirs:
                    for sname in KNOWN_SKILL_NAMES:
                        self.assertTrue((p_proj / rel / sname / "SKILL.md").is_file())
                    self.assertTrue((p_proj / rel / "xian" / "references" / "workflow.md").is_file())
                    self.assertTrue((p_proj / rel / "xian" / "references" / "cli-reference.md").is_file())
                    self.assertEqual((p_proj / rel / "xian-third-party-custom" / "SKILL.md").read_text(encoding="utf-8"), "custom")

                for rel in spec.preferred_user_dirs:
                    for sname in KNOWN_SKILL_NAMES:
                        self.assertTrue((p_home / rel / sname / "SKILL.md").is_file())

                # Second run must be idempotent ('unchanged')
                res_again = install_skills(
                    self.source,
                    p_home,
                    p_proj,
                    [spec.id],
                    force=False,
                    backup_root=p_bkp,
                    install_user=True,
                    dist_root=p_dist,
                    env={},
                )
                dir_statuses = {r["status"] for r in res_again["results"] if r["scope"] in {"user", "project"}}
                self.assertEqual(dir_statuses, {"unchanged"})

    def test_conflict_skip_and_force_backup_with_manifest(self):
        target_skill = self.project / ".qoder" / "skills" / "xian"
        target_skill.mkdir(parents=True)
        (target_skill / "SKILL.md").write_text("---\nname: xian\ndescription: modified\n---\nuser edit\n", encoding="utf-8")

        bkp_dir = self.app_home / "backup"
        res_skip = install_skills(
            self.source,
            self.user_home,
            self.project,
            ["qoder"],
            force=False,
            backup_root=bkp_dir,
            install_user=False,
        )
        statuses = {r["path"]: r["status"] for r in res_skip["results"]}
        self.assertEqual(statuses[str(target_skill)], "skipped-existing")
        self.assertIn("user edit", (target_skill / "SKILL.md").read_text(encoding="utf-8"))
        self.assertFalse(bkp_dir.exists())

        res_force = install_skills(
            self.source,
            self.user_home,
            self.project,
            ["qoder"],
            force=True,
            backup_root=bkp_dir,
            install_user=False,
        )
        statuses_force = {r["path"]: r["status"] for r in res_force["results"]}
        self.assertEqual(statuses_force[str(target_skill)], "installed")
        self.assertNotIn("user edit", (target_skill / "SKILL.md").read_text(encoding="utf-8"))

        manifest_file = bkp_dir / "manifest.jsonl"
        self.assertTrue(manifest_file.is_file())
        records = [json.loads(line) for line in manifest_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["platforms"], ["qoder"])
        self.assertEqual(records[0]["skill"], "xian")
        self.assertEqual(records[0]["original_path"], str(target_skill.resolve()))
        self.assertTrue((Path(records[0]["backup_path"]) / "SKILL.md").is_file())

    def test_shared_physical_targets_write_and_backup_only_once(self):
        # 1. qoder + qoder-cn share .qoder/skills at project scope
        # 2. trae + trae-cn share .trae/skills at project scope
        # 3. codex + antigravity share .agents/skills at project scope
        pairs = [
            (["qoder", "qoder-cn"], ".qoder/skills"),
            (["trae", "trae-cn"], ".trae/skills"),
            (["codex", "antigravity"], ".agents/skills"),
        ]
        for pair, shared_rel in pairs:
            with self.subTest(pair=pair):
                proj = self.root / f"shared_{pair[0]}"
                bkp = self.root / f"bkp_{pair[0]}"
                proj.mkdir()
                # Pre-populate one conflicting skill to verify single backup even under --force
                conflict_dir = proj / shared_rel / "xian"
                conflict_dir.mkdir(parents=True)
                (conflict_dir / "SKILL.md").write_text("old custom content", encoding="utf-8")

                real_copy = apply_mod._copy_skill
                call_counter = {"count": 0}

                def counting_copy(*args, **kwargs):
                    call_counter["count"] += 1
                    return real_copy(*args, **kwargs)

                with patch.object(apply_mod, "_copy_skill", side_effect=counting_copy):
                    report = install_skills(
                        self.source,
                        self.user_home,
                        proj,
                        pair,
                        force=True,
                        backup_root=bkp,
                        install_user=False,
                    )

                self.assertEqual(report["logical_target_count"], 18)
                self.assertEqual(report["physical_write_count"], 9)
                self.assertEqual(call_counter["count"], 9)
                self.assertEqual(len(report["deduplicated_targets"]), 9)

                # Both platforms appear in results with shared_target=True
                by_plat = {p: [r for r in report["results"] if r["platform"] == p] for p in pair}
                for p in pair:
                    self.assertEqual(len(by_plat[p]), 9)
                    self.assertTrue(all(r["shared_target"] for r in by_plat[p]))

                # Only ONE backup created for the modified 'xian' skill
                manifest_lines = (bkp / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(manifest_lines), 1)
                self.assertEqual(json.loads(manifest_lines[0])["platforms"], pair)

    def test_windows_case_insensitive_path_normalization_and_duplicate_client_warning(self):
        if os.name == "nt":
            upper_proj = Path(str(self.project).upper())
            k1, _ = apply_mod.canonical_target_key(self.project / ".agents/skills/xian")
            k2, _ = apply_mod.canonical_target_key(upper_proj / ".AGENTS\\Skills\\XIAN\\")
            self.assertEqual(k1, k2)

        # Case 7.B: Gemini CLI has existing .agents/skills/xian while installing .gemini/skills/xian
        (self.project / ".agents" / "skills" / "xian").mkdir(parents=True)
        (self.project / ".agents" / "skills" / "xian" / "SKILL.md").write_text("legacy copy", encoding="utf-8")

        report = install_skills(
            self.source,
            self.user_home,
            self.project,
            ["gemini-cli"],
            force=False,
            backup_root=self.app_home / "backup",
            install_user=False,
        )
        self.assertTrue(report["duplicate_warnings"])
        self.assertEqual(report["duplicate_warnings"][0]["platform"], "gemini-cli")
        # Existing .agents/skills/xian must NOT be deleted automatically
        self.assertTrue((self.project / ".agents" / "skills" / "xian" / "SKILL.md").is_file())

    def test_dry_run_has_zero_persistent_side_effects(self):
        clean_app = self.root / "dry_app_home"
        clean_user = self.root / "dry_user_home"
        clean_proj = self.root / "dry_project"
        clean_user.mkdir()
        clean_proj.mkdir()

        env_override = {
            "USERPROFILE": str(clean_user),
            "HOME": str(clean_user),
            "XIAN_HOME": str(clean_app),
        }
        with patch.dict(os.environ, env_override, clear=False):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [
                        "install",
                        "--platform",
                        "all",
                        "--project",
                        str(clean_proj),
                        "--user",
                        "--dry-run",
                        "--json",
                    ]
                )
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["dry_run"])
        self.assertEqual(len(payload["selected_platforms"]), 18)
        self.assertTrue(payload["zips"])
        self.assertFalse(clean_app.exists(), "dry-run must not create XIAN_HOME, launchers, install.json, or dist")
        self.assertEqual(list(clean_user.iterdir()), [])
        self.assertEqual(list(clean_proj.iterdir()), [])

    def test_custom_xian_data_does_not_misplace_install_artifacts(self):
        # XIAN_HOME is self.app_home; XIAN_DATA is self.custom_data (under another_drive_sim/game_warehouse)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["install", "--platform", "workbuddy", "--project", str(self.project), "--json"])
        self.assertEqual(code, 0)

        self.assertTrue((self.app_home / "install.json").is_file())
        self.assertTrue((self.app_home / "bin" / "xian.cmd").is_file())
        self.assertTrue((self.app_home / "dist" / "xian-skills-workbuddy.zip").is_file())

        wrong_parent = self.custom_data.parent
        self.assertFalse((wrong_parent / "install.json").exists())
        self.assertFalse((wrong_parent / "dist").exists())
        self.assertFalse((wrong_parent / "backup").exists())


class ZipPackagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = skills_source()

    def tearDown(self):
        self.tmp.cleanup()

    def test_workbuddy_doubao_and_claude_desktop_zip_layouts(self):
        dist = self.root / "dist"
        proj = self.root / "proj"
        proj.mkdir()
        report = install_skills(
            self.source,
            self.root / "home",
            proj,
            ["workbuddy", "doubao-work", "claude-desktop"],
            force=False,
            backup_root=self.root / "backup",
            install_user=True,
            dist_root=dist,
        )
        # Non-directory platforms record skipped_scopes cleanly when project/user scopes are requested
        skipped_platforms = {s["platform"] for s in report["skipped_scopes"]}
        self.assertIn("doubao-work", skipped_platforms)
        self.assertIn("claude-desktop", skipped_platforms)

        wb_zip = dist / "xian-skills-workbuddy.zip"
        db_bundle = dist / "xian-skills-doubao-work.zip"
        self.assertTrue(wb_zip.is_file())
        self.assertTrue(db_bundle.is_file())

        for bundle in (wb_zip, db_bundle):
            with zipfile.ZipFile(bundle) as zf:
                names = zf.namelist()
                skill_mds = [n for n in names if n.endswith("/SKILL.md")]
                self.assertEqual(len(skill_mds), 9)
                self.assertIn("xian/SKILL.md", names)
                self.assertIn("xian/references/workflow.md", names)
                self.assertIn("xian/references/cli-reference.md", names)
                self.assertFalse(any(n.startswith("skills/") for n in names))
                self.assertFalse(any(n.startswith("/") or ".." in n or ":" in n for n in names))

        # Per-skill ZIPs for claude-desktop and doubao-work
        for sub in ("claude-desktop", "doubao-work"):
            sub_dir = dist / sub
            self.assertTrue(sub_dir.is_dir())
            for sname in KNOWN_SKILL_NAMES:
                szip = sub_dir / f"{sname}.zip"
                self.assertTrue(szip.is_file(), f"Missing {szip}")
                with zipfile.ZipFile(szip) as zf:
                    names = zf.namelist()
                    self.assertIn(f"{sname}/SKILL.md", names)
                    self.assertEqual([n for n in names if n.endswith("SKILL.md")], [f"{sname}/SKILL.md"])
                    if sname == "xian":
                        self.assertIn("xian/references/cli-reference.md", names)

    def test_per_skill_root_and_plugin_prefix_layouts(self):
        root_zip = self.root / "xian-root.zip"
        make_zip(self.source / "xian", root_zip, layout="per-skill-root")
        with zipfile.ZipFile(root_zip) as zf:
            self.assertIn("SKILL.md", zf.namelist())
            self.assertIn("references/workflow.md", zf.namelist())

        plugin_zip = self.root / "plugin.zip"
        make_zip(self.source, plugin_zip, layout="bundle-skills-prefix")
        with zipfile.ZipFile(plugin_zip) as zf:
            self.assertIn("skills/xian/SKILL.md", zf.namelist())

    def test_refuses_to_install_through_directory_junction(self):
        if os.name != "nt":
            self.skipTest("directory junctions are a Windows reparse point")
        proj = self.root / "proj"
        outside = self.root / "outside"
        linked = proj / ".qoder" / "skills" / "xian"
        outside.mkdir(parents=True)
        linked.parent.mkdir(parents=True)
        (outside / "secret.txt").write_text("do-not-copy", encoding="utf-8")
        created = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(linked), str(outside)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        with self.assertRaises(XianError):
            install_skills(
                self.source,
                self.root / "home",
                proj,
                ["qoder"],
                force=True,
                backup_root=self.root / "backup",
                install_user=False,
            )
        self.assertEqual((outside / "secret.txt").read_text(encoding="utf-8"), "do-not-copy")
        self.assertFalse((outside / "SKILL.md").exists())

    def test_zip_rejects_sensitive_files_and_unallowed_subdirs(self):
        bad_src = self.root / "bad_skills"
        skill_dir = bad_src / "xian"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("---\nname: xian\ndescription: ok\n---\n", encoding="utf-8")

        for forbidden_name in ("cap.jsonl", "session.pcap", "config.json", "install.json", "helper.exe"):
            bad_file = skill_dir / forbidden_name
            bad_file.write_bytes(b"secret")
            try:
                with self.assertRaises(XianError, msg=f"Should reject {forbidden_name}"):
                    make_zip(bad_src, self.root / "out.zip")
            finally:
                bad_file.unlink()


if __name__ == "__main__":
    unittest.main()
