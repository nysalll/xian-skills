"""Skill installation, platform registry, and cross-shell CLI launcher utilities."""

from xian_skills.install.apply import PLATFORMS, install_skills, make_zip, skills_source, write_receipt
from xian_skills.install.launcher import write_launchers
from xian_skills.install.registry import PLATFORM_SPECS, REGISTRY, detect_all_platforms, detect_platform, get_platform_spec

__all__ = [
    "PLATFORMS",
    "PLATFORM_SPECS",
    "REGISTRY",
    "detect_all_platforms",
    "detect_platform",
    "get_platform_spec",
    "install_skills",
    "make_zip",
    "skills_source",
    "write_launchers",
    "write_receipt",
]
