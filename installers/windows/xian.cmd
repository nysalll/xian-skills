@echo off
setlocal DisableDelayedExpansion

if "%XIAN_LAUNCHER_ACTIVE%"=="1" (
  echo [xian] Recursive launcher call blocked at "%~f0". 1>&2
  echo [xian] Re-run installers\windows\install.ps1 in your xian-skills repository. 1>&2
  exit /b 2
)
set "XIAN_LAUNCHER_ACTIVE=1"

set "SELF_FILE=%~f0"
set "XIAN_APP_HOME="
if defined XIAN_HOME set "XIAN_APP_HOME=%XIAN_HOME%"
if not defined XIAN_APP_HOME if exist "%~dp0..\xian-launcher.txt" for %%D in ("%~dp0..") do set "XIAN_APP_HOME=%%~fD"
if not defined XIAN_APP_HOME if exist "%~dp0..\launcher.json" for %%D in ("%~dp0..") do set "XIAN_APP_HOME=%%~fD"
if not defined XIAN_APP_HOME set "XIAN_APP_HOME=%USERPROFILE%\.xian-skills"
if "%XIAN_APP_HOME:~-1%"=="\" set "XIAN_APP_HOME=%XIAN_APP_HOME:~0,-1%"

set "LAUNCH=%XIAN_APP_HOME%\xian-launcher.txt"
set "PYLAUNCH=%XIAN_APP_HOME%\xian-python.txt"
set "XIANEXE="
set "XIANPY="

set "_CHCP=%SystemRoot%\System32\chcp.com"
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

set "_WHERE=%SystemRoot%\System32\where.exe"
set "FALLBACK_XIAN="
if exist "%_WHERE%" (
  for /f "usebackq delims=" %%I in (`"%_WHERE%" xian 2^>nul`) do (
    if not defined FALLBACK_XIAN if /i not "%%~fI"=="%SELF_FILE%" if /i not "%%~dpI"=="%~dp0" set "FALLBACK_XIAN=%%~fI"
  )
)
if defined FALLBACK_XIAN goto :run_fallback

if defined XIANEXE (
  echo [xian] Recorded CLI executable was not found: "%XIANEXE%" 1>&2
  echo [xian] If the repository or .venv moved, re-run installers\windows\install.ps1 or xian init. 1>&2
  exit /b 2
)
if defined XIANPY (
  echo [xian] Recorded Python runtime was not found: "%XIANPY%" 1>&2
  echo [xian] If the repository or .venv moved, re-run installers\windows\install.ps1 or xian init. 1>&2
  exit /b 2
)

echo [xian] xian CLI launcher is not initialized in "%XIAN_APP_HOME%". 1>&2
echo [xian] Run in repository: powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 1>&2
exit /b 2

:run_exe
set "XIAN_LAUNCHER_ACTIVE="
"%XIANEXE%" %*
exit /b %ERRORLEVEL%

:run_py
set "XIAN_LAUNCHER_ACTIVE="
"%XIANPY%" -m xian_skills %*
exit /b %ERRORLEVEL%

:run_fallback
"%FALLBACK_XIAN%" %*
exit /b %ERRORLEVEL%
