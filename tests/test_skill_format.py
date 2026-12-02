"""Validation tests for all 9 SKILL.md files against the Agent Skills open standard."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xian_skills.install.apply import skills_source
from xian_skills.install.registry import KNOWN_SKILL_NAMES

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FORBIDDEN_ABS_PATTERNS = (
    re.compile(r"[A-Za-z]:\\\\Users\\\\", re.I),
    re.compile(r"[A-Za-z]:/Users/", re.I),
    re.compile(r"comleiting", re.I),
)


def parse_simple_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening --- frontmatter delimiter")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Missing closing --- frontmatter delimiter")

    fm_lines = lines[1:end_idx]
    data: dict[str, str] = {}
    current_key: str | None = None
    folded_mode = False
    buf: list[str] = []

    def flush():
        nonlocal current_key, folded_mode, buf
        if current_key is not None:
            joiner = " " if folded_mode else "\n"
            data[current_key] = joiner.join(part.strip() for part in buf if part.strip()).strip()
        current_key = None
        folded_mode = False
        buf = []

    for raw in fm_lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "\t")) and ":" in raw:
            flush()
            key, rest = raw.split(":", 1)
            current_key = key.strip()
            val = rest.strip()
            if val in {">-", ">", "|-", "|"}:
                folded_mode = val.startswith(">")
            else:
                buf.append(val.strip("\"'"))
        elif current_key is not None:
            buf.append(raw.strip())
        else:
            raise ValueError(f"Invalid YAML line: {raw!r}")
    flush()
    body = "\n".join(lines[end_idx + 1 :])
    return data, body


class SkillFormatTests(unittest.TestCase):
    def test_all_nine_skills_exist_and_follow_standard(self):
        src = skills_source()
        found_dirs = {p.name for p in src.iterdir() if p.is_dir() and not p.name.startswith(".")}
        self.assertEqual(found_dirs, set(KNOWN_SKILL_NAMES))

        for skill_name in sorted(KNOWN_SKILL_NAMES):
            skill_dir = src / skill_name
            skill_md = skill_dir / "SKILL.md"
            with self.subTest(skill=skill_name):
                raw_bytes = skill_md.read_bytes()
                self.assertFalse(raw_bytes.startswith(b"\xef\xbb\xbf"), f"{skill_name}/SKILL.md should be UTF-8 without BOM")
                text = raw_bytes.decode("utf-8")

                meta, body = parse_simple_frontmatter(text)
                self.assertEqual(set(meta.keys()) - ALLOWED_FRONTMATTER_KEYS, set(), f"Non-standard frontmatter keys in {skill_name}")
                self.assertNotIn("whenToUse", meta)
                self.assertEqual(meta.get("name"), skill_name)
                self.assertRegex(meta["name"], NAME_RE)
                self.assertLessEqual(len(meta["name"]), 64)

                desc = meta.get("description", "")
                self.assertTrue(desc, f"{skill_name} missing description")
                self.assertLessEqual(len(desc), 1024)
                # Also verify compatibility with stricter 200-char custom upload limits
                self.assertLessEqual(len(desc), 200, f"{skill_name} description ({len(desc)} chars) exceeds 200 chars")

                # Verify no developer machine paths leaked
                for pat in FORBIDDEN_ABS_PATTERNS:
                    self.assertIsNone(pat.search(text), f"Hardcoded local path matched {pat.pattern} in {skill_name}")

                # Verify no broken relative links or hidden dependency on repo docs/cli.md
                self.assertNotIn("docs/cli.md", body)
                for target in MD_LINK_RE.findall(body):
                    if target.startswith(("http://", "https://", "#")):
                        continue
                    ref_path = (skill_dir / target).resolve()
                    self.assertTrue(ref_path.is_file(), f"Broken relative reference {target} in {skill_name}")
                    self.assertTrue(ref_path.is_relative_to(skill_dir.resolve()))

                # Verify standalone cross-shell CLI invocation instructions exist in every skill
                self.assertIn("bin\\xian.ps1", body)
                self.assertIn("bin\\xian.cmd", body)
                self.assertIn("bin/xian", body)

                # Verify shell syntax hygiene: PowerShell line does not use %USERPROFILE%, CMD line does not use $HOME
                for line in body.splitlines():
                    if "PowerShell" in line:
                        self.assertNotIn("%USERPROFILE%", line)
                    if "Windows CMD" in line:
                        self.assertNotIn("$HOME", line)
                        self.assertNotIn("$env:", line)

    def test_authorization_constraints_preserved_in_sensitive_skills(self):
        src = skills_source()
        for sname in ("xian", "xian-setup", "xian-client", "xian-lua", "xian-capture", "xian-research"):
            body = (src / sname / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("--yes", body, f"{sname} must preserve --yes authorization guidance")


if __name__ == "__main__":
    unittest.main()
