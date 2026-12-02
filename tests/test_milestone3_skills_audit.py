"""Anti-pollution, open-workflow, and ZIP packaging tests for all 9 skills and their `references/` manuals."""

from __future__ import annotations

import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from xian_skills.install.apply import install_skills, skills_source

FORBIDDEN_CONTENT_PATTERNS = (
    re.compile(r"comleiting", re.I),
    re.compile(r"[A-Za-z]:\\Users\\admin", re.I),
    re.compile(r"U[0-9A-Fa-f]{10,}"),
    re.compile(r"_player_pk\d+", re.I),
    re.compile(r"版本答案"),
    re.compile(r"无脑必买"),
)

EXPECTED_REFERENCE_FILES = (
    "xian/references/workflow.md",
    "xian/references/cli-reference.md",
    "xian/references/system-table-map.md",
    "xian-lua/references/lua-pipeline-and-probes.md",
    "xian-research/references/combat-formula-framework.md",
    "xian-research/references/affix-scope-verification.md",
    "xian-research/references/mijing-and-simulation-guide.md",
    "xian-events/references/event-lottery-and-giftpack-patterns.md",
    "xian-updates/references/update-audit-workflow.md",
    "xian-capture/references/zm-protocol-and-combat-messages.md",
    "xian-assets/references/assets-manifest-and-unity-export.md",
)


class Milestone3SkillsAndReferencesTests(unittest.TestCase):
    def test_all_reference_manuals_exist_and_pass_anti_pollution_audit(self):
        src = skills_source()
        for rel in EXPECTED_REFERENCE_FILES:
            fpath = src / rel
            self.assertTrue(fpath.is_file(), f"Missing expected reference manual: {rel}")
            raw = fpath.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {rel}")
            text = raw.decode("utf-8")
            self.assertGreater(len(text), 400, f"Reference manual unexpectedly stubby: {rel}")
            for pat in FORBIDDEN_CONTENT_PATTERNS:
                self.assertIsNone(pat.search(text), f"Forbidden pattern {pat.pattern!r} matched in {rel}")

        # Verify no skill teaches single-sided Lua64 without mentioning `lua build` or `Lua32`
        lua_skill = (src / "xian-lua" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("xian lua build", lua_skill)
        self.assertIn("Lua32", lua_skill)

    def test_references_are_copied_to_platforms_and_packaged_in_zips(self):
        src = skills_source()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proj"
            proj.mkdir()
            user_home = root / "user_home"
            user_home.mkdir()
            dist_dir = root / "dist"
            install_skills(
                src,
                user_home,
                proj,
                ["cursor", "doubao-work", "claude-desktop"],
                force=True,
                backup_root=root / "bkp",
                install_user=False,
                dist_root=dist_dir,
                env={},
            )
            cursor_ref = proj / ".cursor" / "skills" / "xian-research" / "references" / "combat-formula-framework.md"
            self.assertTrue(cursor_ref.is_file())

            bundle_zip = dist_dir / "xian-skills-doubao-work.zip"
            self.assertTrue(bundle_zip.is_file())
            with zipfile.ZipFile(bundle_zip) as zf:
                names = set(zf.namelist())
                self.assertTrue(any(n.endswith("xian-research/references/combat-formula-framework.md") for n in names))
                self.assertTrue(any(n.endswith("xian-events/references/event-lottery-and-giftpack-patterns.md") for n in names))


if __name__ == "__main__":
    unittest.main()
