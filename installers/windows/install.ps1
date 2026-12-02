param(
    [switch]$User,
    [switch]$Force,
    [string]$Platform = "",
    [switch]$DryRun,
    [switch]$AddToPath
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..\..")).Path
Set-Location -LiteralPath $Root

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "没有找到 python。"
    Write-Host "请从 https://www.python.org/downloads/windows/ 安装 Python 3.10 或更新版本，并勾选 Add python.exe to PATH。"
    exit 2
}

$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
$venvXian = Join-Path $Root ".venv\Scripts\xian.exe"

$installArgs = @("install", "--project", $Root)
if ($User) {
    $installArgs += "--user"
}
if ($Force) {
    $installArgs += "--force"
}
if ($Platform -and $Platform.Trim()) {
    $installArgs += @("--platform", $Platform.Trim())
}

if ($DryRun) {
    $installArgs += "--dry-run"
    if ([System.IO.File]::Exists($venvXian)) {
        & $venvXian @installArgs
        exit $LASTEXITCODE
    }
    $prevPythonPath = $env:PYTHONPATH
    try {
        $srcPath = Join-Path $Root "src"
        $env:PYTHONPATH = if ($prevPythonPath) { "$srcPath;$prevPythonPath" } else { $srcPath }
        & $python.Source -m xian_skills @installArgs
        exit $LASTEXITCODE
    } finally {
        if ($null -eq $prevPythonPath) {
            Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
        } else {
            $env:PYTHONPATH = $prevPythonPath
        }
    }
}

if (-not [System.IO.File]::Exists($venvPython)) {
    & $python.Source -m venv (Join-Path $Root ".venv")
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e ".[decode,lua]"
& $venvXian init

$launcherHome = if ($env:XIAN_HOME -and $env:XIAN_HOME.Trim()) {
    $env:XIAN_HOME.Trim()
} else {
    Join-Path $HOME ".xian-skills"
}
$binDir = Join-Path $launcherHome "bin"

if ($AddToPath) {
    $normBin = [System.IO.Path]::GetFullPath($binDir).TrimEnd('\')
    $currentUserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $entries = @()
    if ($currentUserPath) {
        $entries = $currentUserPath -split ';' | Where-Object { $_ -and $_.Trim() }
    }
    $alreadyPresent = $false
    foreach ($entry in $entries) {
        try {
            $fullEntry = [System.IO.Path]::GetFullPath($entry.Trim()).TrimEnd('\')
        } catch {
            $fullEntry = $entry.Trim().TrimEnd('\')
        }
        if ([string]::Equals($fullEntry, $normBin, [System.StringComparison]::OrdinalIgnoreCase)) {
            $alreadyPresent = $true
            break
        }
    }
    if (-not $alreadyPresent) {
        $newUserPath = if ($currentUserPath -and $currentUserPath.Trim()) {
            ($currentUserPath.TrimEnd(';') + ";" + $normBin)
        } else {
            $normBin
        }
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
        $env:Path = "$normBin;$env:Path"
        Write-Host "已将启动器目录加入当前用户 PATH：$normBin（新开终端后可直接运行 xian）"
    } else {
        Write-Host "当前用户 PATH 已包含启动器目录：$normBin"
    }
}

& $venvXian @installArgs
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
& $venvXian doctor --no-device

Write-Host ""
Write-Host "虚拟环境与启动器已就绪（启动器目录：$binDir）。下一步："
Write-Host "  .\.venv\Scripts\xian.exe doctor"
Write-Host "  .\.venv\Scripts\xian.exe status"
Write-Host "  .\.venv\Scripts\xian.exe platforms --detect"
Write-Host "指定平台安装（示例）："
Write-Host '  powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform "qoder,lingma,qwen-code"'
Write-Host "安装到本机已检测客户端的用户目录："
Write-Host "  powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User"
Write-Host "全量安装全部平台到用户目录："
Write-Host "  powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform all -User"
