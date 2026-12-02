"""Unified cross-shell CLI launcher generator for Windows CMD, PowerShell, and POSIX sh."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from xian_skills.config.model import home_dir, normalize_path

CMD_TEMPLATE = """@echo off
setlocal DisableDelayedExpansion

if "%XIAN_LAUNCHER_ACTIVE%"=="1" (
  echo [xian] Recursive launcher call blocked at "%~f0". 1>&2
  echo [xian] Re-run installers\\windows\\install.ps1 in your xian-skills repository. 1>&2
  exit /b 2
)
set "XIAN_LAUNCHER_ACTIVE=1"

set "SELF_FILE=%~f0"
set "XIAN_APP_HOME="
if defined XIAN_HOME set "XIAN_APP_HOME=%XIAN_HOME%"
if not defined XIAN_APP_HOME if exist "%~dp0..\\xian-launcher.txt" for %%D in ("%~dp0..") do set "XIAN_APP_HOME=%%~fD"
if not defined XIAN_APP_HOME if exist "%~dp0..\\launcher.json" for %%D in ("%~dp0..") do set "XIAN_APP_HOME=%%~fD"
if not defined XIAN_APP_HOME set "XIAN_APP_HOME=%USERPROFILE%\\.xian-skills"
if "%XIAN_APP_HOME:~-1%"=="\\" set "XIAN_APP_HOME=%XIAN_APP_HOME:~0,-1%"

set "LAUNCH=%XIAN_APP_HOME%\\xian-launcher.txt"
set "PYLAUNCH=%XIAN_APP_HOME%\\xian-python.txt"
set "XIANEXE="
set "XIANPY="

set "_CHCP=%SystemRoot%\\System32\\chcp.com"
set "_OLDCP="
if exist "%_CHCP%" (
  for /f "tokens=2 delims=:." %%A in ('"%_CHCP%" 2^>nul') do for /f "tokens=1" %%B in ("%%A") do set "_OLDCP=%%B"
  "%_CHCP%" 65001 >nul 2>nul
)

if exist "%LAUNCH%" set /p XIANEXE=<"%LAUNCH%"
if exist "%PYLAUNCH%" set /p XIANPY=<"%PYLAUNCH%"

if defined _OLDCP if exist "%_CHCP%" "%_CHCP%" %_OLDCP% >nul 2>nul

if defined XIANEXE if exist "%XIANEXE%" goto :run_exe
if defined XIANPY if exist "%XIANPY%" goto :run_py

set "_WHERE=%SystemRoot%\\System32\\where.exe"
set "FALLBACK_XIAN="
if exist "%_WHERE%" (
  for /f "usebackq delims=" %%I in (`"%_WHERE%" xian 2^>nul`) do (
    if not defined FALLBACK_XIAN if /i not "%%~fI"=="%SELF_FILE%" if /i not "%%~dpI"=="%~dp0" set "FALLBACK_XIAN=%%~fI"
  )
)
if defined FALLBACK_XIAN goto :run_fallback

if defined XIANEXE (
  echo [xian] Recorded CLI executable was not found: "%XIANEXE%" 1>&2
  echo [xian] If the repository or .venv moved, re-run installers\\windows\\install.ps1 or xian init. 1>&2
  exit /b 2
)
if defined XIANPY (
  echo [xian] Recorded Python runtime was not found: "%XIANPY%" 1>&2
  echo [xian] If the repository or .venv moved, re-run installers\\windows\\install.ps1 or xian init. 1>&2
  exit /b 2
)

echo [xian] xian CLI launcher is not initialized in "%XIAN_APP_HOME%". 1>&2
echo [xian] Run in repository: powershell -ExecutionPolicy Bypass -File .\\installers\\windows\\install.ps1 1>&2
exit /b 2

:run_exe
"%XIANEXE%" %*
exit /b %ERRORLEVEL%

:run_py
"%XIANPY%" -m xian_skills %*
exit /b %ERRORLEVEL%

:run_fallback
"%FALLBACK_XIAN%" %*
exit /b %ERRORLEVEL%
"""

PS1_TEMPLATE = """$ErrorActionPreference = "Stop"
if ($env:XIAN_LAUNCHER_ACTIVE -eq "1") {
    [Console]::Error.WriteLine("[xian] Recursive launcher call blocked at '$PSCommandPath'.")
    [Console]::Error.WriteLine("[xian] Re-run installers\\windows\\install.ps1 in your xian-skills repository.")
    exit 2
}
$env:XIAN_LAUNCHER_ACTIVE = "1"

$selfDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$parentDir = Split-Path -Parent $selfDir
if ($env:XIAN_HOME -and $env:XIAN_HOME.Trim()) {
    $appHome = $env:XIAN_HOME.Trim()
} elseif ([System.IO.File]::Exists((Join-Path $parentDir "launcher.json")) -or [System.IO.File]::Exists((Join-Path $parentDir "xian-launcher.txt"))) {
    $appHome = $parentDir
} else {
    $appHome = Join-Path $HOME ".xian-skills"
}

$xianExe = $null
$pythonExe = $null
$metaPath = Join-Path $appHome "launcher.json"
$txtPath = Join-Path $appHome "xian-launcher.txt"
$pyTxtPath = Join-Path $appHome "xian-python.txt"

if ([System.IO.File]::Exists($metaPath)) {
    try {
        $meta = [System.IO.File]::ReadAllText($metaPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($meta.xian_exe) { $xianExe = [string]$meta.xian_exe }
        if ($meta.python_exe) { $pythonExe = [string]$meta.python_exe }
    } catch {
        $xianExe = $null
    }
}
if (-not $xianExe -and [System.IO.File]::Exists($txtPath)) {
    $xianExe = ([System.IO.File]::ReadAllText($txtPath, [System.Text.Encoding]::UTF8)).Trim()
}
if (-not $pythonExe -and [System.IO.File]::Exists($pyTxtPath)) {
    $pythonExe = ([System.IO.File]::ReadAllText($pyTxtPath, [System.Text.Encoding]::UTF8)).Trim()
}

if ($xianExe -and [System.IO.File]::Exists($xianExe)) {
    & $xianExe @args
    if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
}

if ($pythonExe -and [System.IO.File]::Exists($pythonExe)) {
    & $pythonExe -m xian_skills @args
    if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
}

try {
    $candidates = @(Get-Command xian -All -ErrorAction SilentlyContinue)
    foreach ($cmd in $candidates) {
        $src = $cmd.Source
        if (-not $src) { continue }
        $cmdDir = Split-Path -Parent $src
        if ([string]::Equals($cmdDir, $selfDir, [System.StringComparison]::OrdinalIgnoreCase)) { continue }
        & $src @args
        if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
    }
} finally {
    Remove-Item Env:XIAN_LAUNCHER_ACTIVE -ErrorAction SilentlyContinue
}

if ($xianExe -or $pythonExe) {
    $missing = if ($xianExe) { $xianExe } else { $pythonExe }
    [Console]::Error.WriteLine("[xian] Recorded CLI runtime was not found: '$missing'")
    [Console]::Error.WriteLine("[xian] If the repository or .venv moved, re-run installers\\windows\\install.ps1 or xian init.")
    exit 2
}

[Console]::Error.WriteLine("[xian] xian CLI launcher is not initialized in '$appHome'.")
[Console]::Error.WriteLine("[xian] Run in repository: powershell -ExecutionPolicy Bypass -File .\\installers\\windows\\install.ps1")
exit 2
"""

SH_TEMPLATE = """#!/usr/bin/env sh
set -u

if [ "${XIAN_LAUNCHER_ACTIVE:-}" = "1" ]; then
  echo "[xian] Recursive launcher call blocked at '$0'." >&2
  echo "[xian] Re-run installers/windows/install.ps1 in your xian-skills repository." >&2
  exit 2
fi
export XIAN_LAUNCHER_ACTIVE=1

SELF_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PARENT_DIR=$(CDPATH= cd -- "$SELF_DIR/.." && pwd)

if [ -n "${XIAN_HOME:-}" ]; then
  APP_HOME="$XIAN_HOME"
elif [ -f "$PARENT_DIR/xian-launcher-posix.txt" ] || [ -f "$PARENT_DIR/launcher.json" ] || [ -f "$PARENT_DIR/xian-launcher.txt" ]; then
  APP_HOME="$PARENT_DIR"
else
  APP_HOME="${HOME:-$USERPROFILE}/.xian-skills"
fi

XIAN_EXE=""
XIAN_PY=""
if [ -f "$APP_HOME/xian-launcher-posix.txt" ]; then
  IFS= read -r XIAN_EXE < "$APP_HOME/xian-launcher-posix.txt" || true
elif [ -f "$APP_HOME/xian-launcher.txt" ]; then
  IFS= read -r XIAN_EXE < "$APP_HOME/xian-launcher.txt" || true
fi
if [ -f "$APP_HOME/xian-python-posix.txt" ]; then
  IFS= read -r XIAN_PY < "$APP_HOME/xian-python-posix.txt" || true
elif [ -f "$APP_HOME/xian-python.txt" ]; then
  IFS= read -r XIAN_PY < "$APP_HOME/xian-python.txt" || true
fi

XIAN_EXE=$(printf '%s' "$XIAN_EXE" | tr -d '\\r')
XIAN_PY=$(printf '%s' "$XIAN_PY" | tr -d '\\r')

if [ -n "$XIAN_EXE" ] && [ -f "$XIAN_EXE" ]; then
  exec "$XIAN_EXE" "$@"
fi

if [ -n "$XIAN_PY" ] && [ -f "$XIAN_PY" ]; then
  exec "$XIAN_PY" -m xian_skills "$@"
fi

if [ -f /proc/sys/fs/binfmt_misc/WSLInterop ] || grep -qi microsoft /proc/version 2>/dev/null; then
  echo "[xian] WSL environment detected, but recorded Windows runtime is unreachable from this shell." >&2
  echo "[xian] Run xian from Windows PowerShell / CMD / Git Bash on the host machine where MuMu runs." >&2
  exit 2
fi

if [ -n "$XIAN_EXE" ] || [ -n "$XIAN_PY" ]; then
  MISSING="${XIAN_EXE:-$XIAN_PY}"
  echo "[xian] Recorded CLI runtime was not found: '$MISSING'" >&2
  echo "[xian] If the repository or .venv moved, re-run installers/windows/install.ps1 or xian init." >&2
  exit 2
fi

echo "[xian] xian CLI launcher is not initialized in '$APP_HOME'." >&2
echo "[xian] Run in repository: powershell -ExecutionPolicy Bypass -File ./installers/windows/install.ps1" >&2
exit 2
"""


def find_repo_root(start: Path | None = None) -> Path | None:
    candidates: list[Path] = []
    env_root = os.environ.get("XIAN_ROOT")
    if env_root:
        norm = normalize_path(env_root)
        if norm:
            candidates.append(norm)
    if start is not None:
        candidates.append(Path(start))
        candidates.extend(Path(start).parents)
    candidates.extend(Path(__file__).resolve().parents)
    seen: set[Path] = set()
    for folder in candidates:
        folder = Path(folder)
        if folder in seen:
            continue
        seen.add(folder)
        marker = folder / "pyproject.toml"
        if marker.is_file() and (folder / "skills").is_dir():
            try:
                if "xian-skills" in marker.read_text(encoding="utf-8"):
                    return folder.resolve()
            except OSError:
                continue
    return None


def detect_cli_targets(python_executable: str | Path | None = None) -> dict:
    py_path = Path(python_executable or sys.executable)
    try:
        # Preserve venv symlink entry if present on POSIX, resolve directory safely on Windows
        if os.name == "nt":
            py_resolved = py_path.resolve()
        else:
            py_resolved = py_path.parent.resolve() / py_path.name
    except OSError:
        py_resolved = py_path

    exe_candidates = [
        py_resolved.with_name("xian.exe"),
        py_resolved.parent / "Scripts" / "xian.exe",
        py_resolved.with_name("xian"),
    ]
    xian_exe: Path | None = None
    for cand in exe_candidates:
        if cand.is_file():
            xian_exe = cand
            break

    repo_root = find_repo_root()
    return {
        "xian_exe": str(xian_exe) if xian_exe else "",
        "xian_exe_posix": xian_exe.as_posix() if xian_exe else "",
        "python_exe": str(py_resolved),
        "python_exe_posix": py_resolved.as_posix(),
        "repo_root": str(repo_root) if repo_root else "",
    }


def write_launchers(
    base_home: Path | None = None,
    *,
    xian_exe: str | Path | None = None,
    python_exe: str | Path | None = None,
    repo_root: str | Path | None = None,
) -> dict:
    """Write unified cross-shell launchers and UTF-8 metadata under XIAN_HOME."""
    root = normalize_path(base_home) if base_home else home_dir()
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    detected = detect_cli_targets(python_exe)
    final_xian = str(Path(xian_exe)) if xian_exe else detected["xian_exe"]
    final_xian_posix = Path(final_xian).as_posix() if final_xian else ""
    final_py = str(Path(python_exe)) if python_exe else detected["python_exe"]
    final_py_posix = Path(final_py).as_posix() if final_py else ""
    final_repo = str(Path(repo_root)) if repo_root else detected["repo_root"]

    # Write UTF-8 (no BOM) text files so cmd.exe `set /p` under code page 65001 never ingests BOM bytes
    launcher_txt = root / "xian-launcher.txt"
    if final_xian:
        launcher_txt.write_bytes((final_xian + "\r\n").encode("utf-8"))
        (root / "xian-launcher-posix.txt").write_bytes((final_xian_posix + "\n").encode("utf-8"))
    elif launcher_txt.exists():
        launcher_txt.unlink()

    py_txt = root / "xian-python.txt"
    if final_py:
        py_txt.write_bytes((final_py + "\r\n").encode("utf-8"))
        (root / "xian-python-posix.txt").write_bytes((final_py_posix + "\n").encode("utf-8"))

    metadata = {
        "schema": 1,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "xian_home": str(root),
        "xian_exe": final_xian,
        "python_exe": final_py,
        "repo_root": final_repo,
    }
    meta_path = root / "launcher.json"
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cmd_path = bin_dir / "xian.cmd"
    cmd_body = CMD_TEMPLATE.replace("\r\n", "\n").replace("\n", "\r\n")
    cmd_path.write_bytes(cmd_body.encode("ascii"))

    ps1_path = bin_dir / "xian.ps1"
    ps1_body = PS1_TEMPLATE.replace("\r\n", "\n").replace("\n", "\r\n")
    # UTF-8 with BOM ensures Windows PowerShell 5.1 and PowerShell 7 agree on encoding
    ps1_path.write_text(ps1_body, encoding="utf-8-sig")

    sh_path = bin_dir / "xian"
    sh_body = SH_TEMPLATE.replace("\r\n", "\n")
    sh_path.write_bytes(sh_body.encode("utf-8"))
    try:
        sh_path.chmod(0o755)
    except OSError:
        pass

    return {
        "app_home": str(root),
        "bin_dir": str(bin_dir),
        "cmd": str(cmd_path),
        "ps1": str(ps1_path),
        "sh": str(sh_path),
        "metadata": str(meta_path),
        "launcher_txt": str(launcher_txt),
        "xian_exe": final_xian,
        "python_exe": final_py,
        "repo_root": final_repo,
    }
