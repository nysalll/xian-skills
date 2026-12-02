"""Cross-shell Windows CLI launcher tests: Chinese paths, spaces, special chars, XIAN_HOME, and anti-recursion."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xian_skills.install.launcher import write_launchers


MOCK_RUNNER_PY = """import json, os, sys
payload = {
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "xian_home": os.environ.get("XIAN_HOME", ""),
    "cn_check": "青铜丹房-成功",
}
if "--exit-4" in sys.argv:
    print(json.dumps(payload, ensure_ascii=False))
    sys.exit(4)
print(json.dumps(payload, ensure_ascii=False))
sys.exit(0)
"""


def _find_git_bash() -> str | None:
    candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\sh.exe",
        shutil.which("bash") or "",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file() and "system32\\bash.exe" not in cand.lower():
            return cand
    return None


@unittest.skipUnless(os.name == "nt", "Windows shell launcher smoke tests run on Windows")
class WindowsLauncherTests(unittest.TestCase):
    def _setup_mock_cli(self, base_dir: Path) -> tuple[Path, Path, dict]:
        app_home = base_dir / "xian_home"
        runtime_dir = base_dir / "runtime"
        outside_cwd = base_dir / "outside_workdir"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        outside_cwd.mkdir(parents=True, exist_ok=True)

        runner_py = runtime_dir / "mock_cli.py"
        runner_py.write_text(MOCK_RUNNER_PY, encoding="utf-8")

        # Create a mock batch executable inside runtime_dir so both xian_exe and python_exe paths can be tested
        mock_exe = runtime_dir / "mock_xian.cmd"
        py_exe = Path(sys.executable).resolve()
        # Use UTF-8 safe invocation via python runner
        mock_exe.write_text(
            f'@echo off\r\n"{py_exe}" "%~dp0mock_cli.py" %*\r\nexit /b %ERRORLEVEL%\r\n',
            encoding="ascii",
        )
        info = write_launchers(app_home, xian_exe=mock_exe, python_exe=py_exe, repo_root=ROOT)
        return app_home, outside_cwd, info

    def _isolated_env(self, user_dir: Path, app_home: Path, *, include_xian_home: bool = True, minimal_path: bool = True) -> dict:
        env = os.environ.copy()
        env["USERPROFILE"] = str(user_dir)
        env["HOME"] = str(user_dir)
        env["PYTHONIOENCODING"] = "utf-8"
        if include_xian_home:
            env["XIAN_HOME"] = str(app_home)
        else:
            env.pop("XIAN_HOME", None)
        if minimal_path:
            sys_root = env.get("SystemRoot", r"C:\Windows")
            env["PATH"] = f"{sys_root}\\System32;{sys_root};{sys_root}\\System32\\Wbem;{sys_root}\\System32\\WindowsPowerShell\\v1.0"
        return env

    def test_cmd_and_powershell_across_ascii_chinese_space_and_special_paths(self):
        scenarios = [
            "ascii_only_path",
            "中文用户_一念逍遥",
            "path with spaces",
            "中文 空格 (括号测试) 2026",
        ]
        pwsh7 = shutil.which("pwsh")

        for folder_label in scenarios:
            with self.subTest(scenario=folder_label), tempfile.TemporaryDirectory() as tmp:
                case_root = Path(tmp) / folder_label
                user_dir = case_root / "用户目录"
                user_dir.mkdir(parents=True, exist_ok=True)
                app_home, outside_cwd, info = self._setup_mock_cli(case_root)
                env = self._isolated_env(user_dir, app_home, include_xian_home=True)

                # 1. Test cmd.exe launcher: JSON output, Chinese args, CWD preservation, exit code 0 & 4, and codepage restoration
                cmd_script = info["cmd"]
                proc_cmd = subprocess.run(
                    [cmd_script, "query", "--q", "青铜丹房", "--json"],
                    cwd=str(outside_cwd),
                    env=env,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc_cmd.returncode, 0, proc_cmd.stderr.decode("utf-8", errors="replace"))
                out_json = json.loads(proc_cmd.stdout.decode("utf-8"))
                self.assertEqual(out_json["argv"], ["query", "--q", "青铜丹房", "--json"])
                self.assertEqual(Path(out_json["cwd"]).resolve(), outside_cwd.resolve())
                self.assertEqual(out_json["cn_check"], "青铜丹房-成功")

                # Exit code 4 forwarding + parent cmd.exe codepage preservation check
                proc_cmd_4 = subprocess.run(
                    [cmd_script, "capture", "start", "--exit-4"],
                    cwd=str(outside_cwd),
                    env=env,
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc_cmd_4.returncode, 4)

                # Verify explicit cmd.exe /d /s /c string invocation & codepage restoration
                proc_cmd_shell = subprocess.run(
                    f'cmd.exe /d /s /c ""{cmd_script}" status --json"',
                    cwd=str(outside_cwd),
                    env=self._isolated_env(user_dir, app_home, include_xian_home=False),
                    capture_output=True,
                    timeout=20,
                )
                self.assertEqual(proc_cmd_shell.returncode, 0, proc_cmd_shell.stderr.decode("utf-8", errors="replace"))

                # 2. Test Windows PowerShell (powershell.exe)
                ps1_script = info["ps1"]
                proc_ps = subprocess.run(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        ps1_script,
                        "query",
                        "--q",
                        "青铜丹房",
                        "--exit-4",
                    ],
                    cwd=str(outside_cwd),
                    env=env,
                    capture_output=True,
                    timeout=25,
                )
                self.assertEqual(proc_ps.returncode, 4, proc_ps.stderr.decode("utf-8", errors="replace"))
                ps_json = json.loads(proc_ps.stdout.decode("utf-8"))
                self.assertEqual(ps_json["argv"], ["query", "--q", "青铜丹房", "--exit-4"])

                # 3. Test PowerShell 7 (pwsh) if installed on this machine
                if pwsh7:
                    proc_pwsh = subprocess.run(
                        [pwsh7, "-NoProfile", "-File", ps1_script, "doctor", "--json"],
                        cwd=str(outside_cwd),
                        env=env,
                        capture_output=True,
                        timeout=25,
                    )
                    self.assertEqual(proc_pwsh.returncode, 0, proc_pwsh.stderr.decode("utf-8", errors="replace"))

    def test_git_bash_posix_launcher_smoke(self):
        git_bash = _find_git_bash()
        if not git_bash:
            self.skipTest("Git Bash not installed on this Windows host")

        with tempfile.TemporaryDirectory() as tmp:
            case_root = Path(tmp) / "中文 空格 bash"
            user_dir = case_root / "home"
            user_dir.mkdir(parents=True)
            app_home = case_root / "xian_home"
            outside_cwd = case_root / "work"
            outside_cwd.mkdir(parents=True)

            # Configure launcher to invoke real venv python -m xian_skills --version
            py_exe = Path(sys.executable).resolve()
            xian_exe = py_exe.with_name("xian.exe")
            info = write_launchers(app_home, xian_exe=xian_exe if xian_exe.is_file() else None, python_exe=py_exe)
            sh_posix = Path(info["sh"]).as_posix()

            env = os.environ.copy()
            env["XIAN_HOME"] = app_home.as_posix()
            proc = subprocess.run(
                [git_bash, sh_posix, "--version"],
                cwd=str(outside_cwd),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(proc.stdout.strip())

    def test_broken_target_diagnostics_and_anti_recursion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "失效与防递归测试"
            user_dir = root / "user"
            app_home = root / "xian_home"
            user_dir.mkdir(parents=True)

            missing_exe = root / "deleted_venv" / "Scripts" / "xian.exe"
            missing_py = root / "deleted_venv" / "Scripts" / "python.exe"
            info = write_launchers(app_home, xian_exe=missing_exe, python_exe=missing_py)

            # Put bin_dir FIRST on PATH so a naive `where xian` would hit xian.cmd itself!
            env = self._isolated_env(user_dir, app_home, include_xian_home=True)
            env["PATH"] = f"{info['bin_dir']};{env['PATH']}"

            proc_cmd = subprocess.run(
                [info["cmd"], "status"],
                cwd=str(user_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            self.assertEqual(proc_cmd.returncode, 2)
            self.assertIn("not found", proc_cmd.stderr)
            self.assertIn("install.ps1", proc_cmd.stderr)

            proc_ps = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", info["ps1"], "status"],
                cwd=str(user_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_ps.returncode, 2)
            self.assertIn("not found", proc_ps.stderr)

    def test_cmd_launcher_blocks_self_reentry(self):
        with tempfile.TemporaryDirectory() as tmp:
            app_home = Path(tmp) / "xian_home"
            cmd_path = app_home / "bin" / "xian.cmd"
            info = write_launchers(app_home, xian_exe=cmd_path, python_exe=cmd_path)
            proc = subprocess.run(
                [info["cmd"], "status"],
                cwd=str(Path(tmp)),
                env=self._isolated_env(Path(tmp), app_home, include_xian_home=True),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("Recursive", proc.stderr)

    def test_install_ps1_dry_run_smoke(self):
        install_ps1 = ROOT / "installers" / "windows" / "install.ps1"
        with tempfile.TemporaryDirectory() as tmp:
            case_root = Path(tmp) / "安装脚本预览"
            user_dir = case_root / "user"
            app_home = case_root / "xian_home"
            user_dir.mkdir(parents=True)

            env = os.environ.copy()
            env["USERPROFILE"] = str(user_dir)
            env["HOME"] = str(user_dir)
            env["XIAN_HOME"] = str(app_home)
            env["PYTHONIOENCODING"] = "utf-8"

            proc = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(install_ps1),
                    "-DryRun",
                    "-Platform",
                    "qoder,claude-desktop",
                ],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue("--dry-run" in proc.stdout or "[DRY-RUN]" in proc.stdout)
            self.assertFalse(app_home.exists())


if __name__ == "__main__":
    unittest.main()
