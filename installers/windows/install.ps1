param(
    [switch]$User,
    [switch]$Force,
    [string]$Platform = "",
    [switch]$Lite,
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
$bootstrapPython = $python.Source
if ([System.IO.File]::Exists($venvPython)) {
    $bootstrapPython = $venvPython
}
& $bootstrapPython -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 2)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "需要可用的 Python 3.10 或更高版本，请同时检查仓库中的 .venv。"
    exit 2
}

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
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$package = if ($Lite) { "." } else { ".[decode,lua]" }
& $venvPython -m pip install -e $package
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $venvXian init
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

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
& $venvXian --version
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "请检查技能安装结果，在项目目录新开 AI 对话，先核对本地客户端版本、导表和索引。"
if ($Lite) {
    Write-Host "本次跳过游戏解析依赖。需要时可去掉 -Lite 重新运行。"
}
