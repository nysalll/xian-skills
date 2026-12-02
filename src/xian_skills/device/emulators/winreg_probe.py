"""Read-only, non-intrusive Windows registry and host probe helpers with full mockability.

Security & privacy rules:
- Imports `winreg` on demand so non-Windows environments and offline unit tests never fail.
- Reads only software installation keys (`SOFTWARE\\...` and `Uninstall`).
- Never reads Windows Explorer `UserAssist`, `MuiCache`, shell history, or user credentials.
- Safe fallback on missing keys, permission errors, or 32/64-bit registry view differences.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from xian_skills.config.model import normalize_path_str

HIVE_HKLM = "HKLM"
HIVE_HKCU = "HKCU"
VIEW_DEFAULT = "default"
VIEW_64 = "64"
VIEW_32 = "32"

UNINSTALL_SUBKEYS: tuple[str, ...] = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)

_QUOTED_EXE_RE = re.compile(r'^"([^"]+)"')
_EXE_TOKEN_RE = re.compile(r"^(.+?\.exe)\b", re.I)


def parse_executable_from_command(raw: str | None) -> str:
    """Extract a clean filesystem path from registry UninstallString / DisplayIcon values.

    Handles:
    - Quoted paths with arguments: `"E:\\Program Files (x86)\\Microvirt\\MEmu\\uninstall.exe" -u`
    - Unquoted paths with spaces & arguments: `C:\\Program Files\\BlueStacks_nxt\\Uninstaller.exe -tmp`
    - Icon index suffixes: `"D:\\中文路径 (测试)\\Nox\\bin\\Nox.exe",0`
    """
    if not raw:
        return ""
    text = str(raw).strip()
    if not text:
        return ""
    # Strip trailing icon index `,0` or `,-101` when outside or after quotes
    quoted = _QUOTED_EXE_RE.match(text)
    if quoted:
        candidate = quoted.group(1).strip()
        return normalize_path_str(candidate)
    # Remove icon index on unquoted icon paths like `D:\Nox\bin\Nox.exe,0`
    if "," in text and text.rsplit(",", 1)[1].strip().lstrip("-").isdigit():
        text = text.rsplit(",", 1)[0].strip()
    m = _EXE_TOKEN_RE.match(text)
    if m:
        return normalize_path_str(m.group(1).strip())
    return normalize_path_str(text)


def dedupe_paths(paths: list[Path | str]) -> list[Path]:
    """Deduplicate paths case-insensitively while preserving discovery order."""
    out: list[Path] = []
    seen: set[str] = set()
    for raw in paths:
        cleaned = normalize_path_str(raw)
        if not cleaned:
            continue
        p = Path(cleaned)
        try:
            key = os.path.normcase(str(p.resolve())) if p.exists() else os.path.normcase(str(p))
        except OSError:
            key = os.path.normcase(str(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


class RegistryReader:
    """Abstract read-only interface for Windows registry queries."""

    def query_value(self, hive: str, subkey: str, value_name: str, view: str = VIEW_DEFAULT) -> Any:
        return None

    def list_subkeys(self, hive: str, subkey: str, view: str = VIEW_DEFAULT) -> list[str]:
        return []

    def query_across_views(
        self,
        subkey: str,
        value_name: str,
        *,
        hives: tuple[str, ...] = (HIVE_HKCU, HIVE_HKLM),
        views: tuple[str, ...] = (VIEW_64, VIEW_32, VIEW_DEFAULT),
    ) -> list[tuple[str, Any]]:
        """Return all distinct `(source_label, value)` hits across requested hives and views."""
        hits: list[tuple[str, Any]] = []
        seen: set[str] = set()
        for hive in hives:
            for view in views:
                val = self.query_value(hive, subkey, value_name, view=view)
                if val is None or val == "":
                    continue
                sig = f"{val!r}"
                if sig not in seen:
                    seen.add(sig)
                    hits.append((f"reg:{hive}\\{subkey}[{value_name}]({view})", val))
        return hits


class NullRegistryReader(RegistryReader):
    """No-op registry reader for non-Windows hosts or disabled registry probing."""


class WinregReader(RegistryReader):
    """On-demand standard-library `winreg` reader with safe error handling."""

    def __init__(self) -> None:
        try:
            import winreg  # type: ignore[import-not-found]

            self._winreg = winreg
        except ImportError:
            self._winreg = None

    def _open_flags(self, view: str) -> int:
        w = self._winreg
        if w is None:
            return 0
        flags = w.KEY_READ
        if view == VIEW_64:
            flags |= getattr(w, "KEY_WOW64_64KEY", 0)
        elif view == VIEW_32:
            flags |= getattr(w, "KEY_WOW64_32KEY", 0)
        return flags

    def _hive_handle(self, hive: str):
        w = self._winreg
        if w is None:
            return None
        if hive == HIVE_HKLM:
            return w.HKEY_LOCAL_MACHINE
        if hive == HIVE_HKCU:
            return w.HKEY_CURRENT_USER
        return None

    def query_value(self, hive: str, subkey: str, value_name: str, view: str = VIEW_DEFAULT) -> Any:
        w = self._winreg
        root = self._hive_handle(hive)
        if w is None or root is None:
            return None
        try:
            with w.OpenKey(root, subkey, 0, self._open_flags(view)) as handle:
                val, _kind = w.QueryValueEx(handle, value_name)
                return val
        except OSError:
            return None

    def list_subkeys(self, hive: str, subkey: str, view: str = VIEW_DEFAULT) -> list[str]:
        w = self._winreg
        root = self._hive_handle(hive)
        if w is None or root is None:
            return []
        names: list[str] = []
        try:
            with w.OpenKey(root, subkey, 0, self._open_flags(view)) as handle:
                idx = 0
                while True:
                    try:
                        names.append(w.EnumKey(handle, idx))
                        idx += 1
                    except OSError:
                        break
        except OSError:
            return []
        return names


class DictRegistryReader(RegistryReader):
    """In-memory synthetic registry reader for deterministic unit tests.

    Keys in `entries` are normalized `(hive.upper(), view, subkey_lower)` -> `{value_name_lower: value}`
    or `view="*"` to match all views. `failing_keys` simulates PermissionError / OSError.
    """

    def __init__(
        self,
        entries: Mapping[tuple[str, str, str], Mapping[str, Any]] | None = None,
        *,
        failing_prefixes: tuple[str, ...] = (),
    ) -> None:
        self._data: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._raw_case_subkeys: dict[tuple[str, str, str], str] = {}
        self._failing = tuple(p.replace("/", "\\").lower().strip("\\") for p in failing_prefixes)
        for (hive, view, subkey), values in (entries or {}).items():
            norm_sub = subkey.replace("/", "\\").strip("\\")
            key = (hive.upper(), view, norm_sub.lower())
            self._data[key] = {str(k).lower(): v for k, v in values.items()}
            self._raw_case_subkeys[key] = norm_sub

    def _is_blocked(self, subkey: str) -> bool:
        norm = subkey.replace("/", "\\").lower().strip("\\")
        return any(norm == p or norm.startswith(p + "\\") for p in self._failing)

    def query_value(self, hive: str, subkey: str, value_name: str, view: str = VIEW_DEFAULT) -> Any:
        if self._is_blocked(subkey):
            return None
        norm_sub = subkey.replace("/", "\\").strip("\\").lower()
        val_key = value_name.lower()
        for v_candidate in (view, "*"):
            bucket = self._data.get((hive.upper(), v_candidate, norm_sub))
            if bucket is not None and val_key in bucket:
                return bucket[val_key]
        # Automatic WOW6432Node aliasing when caller queries 32-bit view on SOFTWARE\...
        if view == VIEW_32 and norm_sub.startswith("software\\") and not norm_sub.startswith("software\\wow6432node\\"):
            wow_sub = "software\\wow6432node\\" + norm_sub[len("software\\") :]
            for v_candidate in (VIEW_32, VIEW_DEFAULT, VIEW_64, "*"):
                bucket = self._data.get((hive.upper(), v_candidate, wow_sub))
                if bucket is not None and val_key in bucket:
                    return bucket[val_key]
        return None

    def list_subkeys(self, hive: str, subkey: str, view: str = VIEW_DEFAULT) -> list[str]:
        if self._is_blocked(subkey):
            return []
        prefix = subkey.replace("/", "\\").strip("\\").lower()
        prefixes = [prefix]
        if view == VIEW_32 and prefix.startswith("software\\") and not prefix.startswith("software\\wow6432node\\"):
            prefixes.append("software\\wow6432node\\" + prefix[len("software\\") :])
        children: list[str] = []
        seen: set[str] = set()
        for (h, v, full_low), orig in self._raw_case_subkeys.items():
            if h != hive.upper() or v not in {view, "*", VIEW_DEFAULT}:
                continue
            for pfx in prefixes:
                tag = pfx + "\\"
                if full_low.startswith(tag):
                    rest_orig = orig[len(orig) - (len(full_low) - len(tag)) :]
                    child = rest_orig.split("\\", 1)[0]
                    if child.lower() not in seen:
                        seen.add(child.lower())
                        children.append(child)
        return children


def default_drive_roots(env: Mapping[str, str] | None = None) -> tuple[Path, ...]:
    """Return existing fixed local drive roots without scanning directory trees."""
    if os.name != "nt":
        return ()
    env_map = os.environ if env is None else env
    candidates: list[Path] = []
    sys_drive = (env_map.get("SystemDrive") or "C:").rstrip("\\/")
    if sys_drive:
        candidates.append(Path(sys_drive + "\\"))
    for letter in "CDEFGH":
        root = Path(f"{letter}:\\")
        try:
            if root.exists():
                candidates.append(root)
        except OSError:
            continue
    return tuple(dedupe_paths(candidates))


def query_running_emulator_executables() -> list[str]:
    """Lightweight, read-only check for known emulator host process paths on Windows.

    Never starts or stops processes. Returns empty list if unavailable or on non-Windows.
    """
    if os.name != "nt":
        return []
    names = (
        "MuMuPlayer.exe",
        "MuMuNxMain.exe",
        "MuMuNxDevice.exe",
        "NemuPlayer.exe",
        "dnplayer.exe",
        "LDPlayer.exe",
        "Nox.exe",
        "HD-Player.exe",
        "Bluestacks.exe",
        "MEmu.exe",
        "AndroidEmulator.exe",
        "AndroidEmulatorEx.exe",
        "aow_exe.exe",
        "Androws.exe",
        "qemu-system-x86_64.exe",
    )
    quoted_filter = " or ".join(f"Name = '{n}'" for n in names)
    cmd = f"Get-CimInstance Win32_Process -Filter \"{quoted_filter}\" | ForEach-Object {{ $_.ExecutablePath }}"
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    found: list[str] = []
    for line in (proc.stdout or "").splitlines():
        cleaned = normalize_path_str(line.strip())
        if cleaned and cleaned not in found:
            found.append(cleaned)
    return found


@dataclass
class ProbeContext:
    """Injectable discovery environment for zero-side-effect production and synthetic tests."""

    registry: RegistryReader = field(default_factory=lambda: WinregReader() if os.name == "nt" else NullRegistryReader())
    env: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    drive_roots: tuple[Path, ...] | None = None
    program_data: Path | None = None
    explicit_emulator_type: str = "auto"
    explicit_emulator_path: str = ""
    explicit_emulator_instance: str = ""
    running_executables: list[str] | None = None
    which_fn: Callable[[str], str | None] | None = None
    probe_processes: bool = False

    def drives(self) -> tuple[Path, ...]:
        if self.drive_roots is not None:
            return self.drive_roots
        return default_drive_roots(self.env)

    def programdata_dir(self) -> Path | None:
        if self.program_data is not None:
            return self.program_data
        raw = self.env.get("PROGRAMDATA") or self.env.get("ProgramData") or ""
        return Path(normalize_path_str(raw)) if raw else None

    def localappdata_dir(self) -> Path | None:
        raw = self.env.get("LOCALAPPDATA") or ""
        return Path(normalize_path_str(raw)) if raw else None

    def appdata_dir(self) -> Path | None:
        raw = self.env.get("APPDATA") or ""
        return Path(normalize_path_str(raw)) if raw else None

    def running_paths(self) -> list[Path]:
        if self.running_executables is not None:
            return dedupe_paths(self.running_executables)
        if self.probe_processes:
            return dedupe_paths(query_running_emulator_executables())
        return []

    def is_dir_running(self, directory: Path | str) -> bool | None:
        """Check whether any known running emulator process resides inside `directory`.

        Returns `None` when process list was not probed, `True`/`False` when process list is known.
        """
        if self.running_executables is None and not self.probe_processes:
            return None
        procs = self.running_paths()
        if not directory:
            return False
        try:
            target = Path(directory).resolve()
        except OSError:
            target = Path(directory)
        target_norm = os.path.normcase(str(target)).rstrip("\\/")
        for exe in procs:
            try:
                exe_norm = os.path.normcase(str(exe.resolve()))
            except OSError:
                exe_norm = os.path.normcase(str(exe))
            if exe_norm == target_norm or exe_norm.startswith(target_norm + os.sep):
                return True
        return False


def query_uninstall_entries(
    registry: RegistryReader,
    subkey_names: tuple[str, ...],
) -> list[tuple[str, dict[str, str]]]:
    """Look up specific Uninstall subkeys across HKCU/HKLM and 32/64-bit views."""
    results: list[tuple[str, dict[str, str]]] = []
    wanted = {name.lower(): name for name in subkey_names}
    seen_sigs: set[str] = set()

    for hive in (HIVE_HKCU, HIVE_HKLM):
        for view in (VIEW_64, VIEW_32, VIEW_DEFAULT):
            for base_subkey in UNINSTALL_SUBKEYS:
                # Check direct subkey names without needing full EnumKey if possible, plus EnumKey match
                present = set(registry.list_subkeys(hive, base_subkey, view=view))
                candidates = list(subkey_names) + [k for k in present if k.lower() in wanted]
                checked_low: set[str] = set()
                for sub_name in candidates:
                    if sub_name.lower() in checked_low:
                        continue
                    checked_low.add(sub_name.lower())
                    full = f"{base_subkey}\\{sub_name}"
                    info: dict[str, str] = {}
                    for field_name in ("InstallLocation", "UninstallString", "DisplayIcon", "DisplayVersion", "DisplayName"):
                        val = registry.query_value(hive, full, field_name, view=view)
                        if isinstance(val, str) and val.strip():
                            info[field_name] = val.strip()
                    if not info:
                        continue
                    sig = f"{info.get('InstallLocation', '')}|{info.get('UninstallString', '')}|{info.get('DisplayIcon', '')}"
                    if sig in seen_sigs:
                        continue
                    seen_sigs.add(sig)
                    results.append((f"reg:{hive}\\{full}({view})", info))
    return results
