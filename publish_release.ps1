param(
    [string]$Tag = "",
    [string]$Title = "",
    [string]$NotesFile = "RELEASE_NOTES.md",
    [switch]$Rebuild,
    [switch]$SkipInstall,
    [switch]$Draft
)

$ErrorActionPreference = "Stop"

Write-Host "=== Whisper SRT 本機 Build 發布至 GitHub Release ===" -ForegroundColor Cyan

# 1. 檢查 GitHub CLI (gh) 是否已安裝並登入
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Error "找不到 GitHub CLI (gh)。請先執行：winget install GitHub.cli，安裝後重開終端機並執行 gh auth login。"
    return
}

try {
    & gh auth status 2>&1 | Out-Null
} catch {
    Write-Error "GitHub CLI 尚未登入，請先執行：gh auth login"
    return
}

# 2. 取得 Python 執行路徑以讀取 app_config.yml
$venvPython = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
$pythonExe = if (Test-Path $venvPython) { $venvPython } else { "python" }

$cfgJson = & $pythonExe -c "import json; from app_config import load_app_config; print(json.dumps(load_app_config('app_config.yml'), ensure_ascii=False))"
$cfg = $cfgJson | ConvertFrom-Json

$version = $cfg.app.version
$appTitle = $cfg.app.title
$exeName = $cfg.build.exe_name

if (-not $Tag) {
    $Tag = if ($version.StartsWith("v")) { $version } else { "v$version" }
}
if (-not $Title) {
    $Title = "$Tag — $appTitle"
}

$exePath = Join-Path $PSScriptRoot "dist\$exeName.exe"

# 3. 若指定 -Rebuild 或找不到 .exe，自動執行 build_exe.ps1
if ($Rebuild -or (-not (Test-Path $exePath))) {
    Write-Host "正在建置本機執行檔：$exeName.exe ..." -ForegroundColor Cyan
    $buildScript = Join-Path $PSScriptRoot "build_exe.ps1"
    if ($SkipInstall) {
        & $buildScript -SkipInstall
    } else {
        & $buildScript
    }
}

if (-not (Test-Path $exePath)) {
    Write-Error "找不到要上傳的執行檔：$exePath"
    return
}

# 4. 確認 Release 說明檔
$resolvedNotes = Join-Path $PSScriptRoot $NotesFile
if (-not (Test-Path $resolvedNotes)) {
    Write-Error "找不到版本說明檔案：$resolvedNotes（請建立該檔案或用 -NotesFile 指定其他檔案）"
    return
}

$sizeMB = [math]::Round((Get-Item $exePath).Length / 1MB, 1)
Write-Host ""
Write-Host "發布資訊確認：" -ForegroundColor Yellow
Write-Host "  Tag      : $Tag"
Write-Host "  Title    : $Title"
Write-Host "  Asset    : $exePath（約 $sizeMB MB）"
Write-Host "  Notes    : $resolvedNotes"
Write-Host "  Draft    : $Draft"
Write-Host ""

# 5. 檢查該 Tag 的 Release 是否已存在：已存在則更新說明並覆蓋上傳 .exe，否則建立新 Release
$releaseExists = $false
$prevErrPref = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& gh release view $Tag 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    $releaseExists = $true
}
$ErrorActionPreference = $prevErrPref

if ($releaseExists) {
    Write-Host "偵測到 Release $Tag 已存在，將更新說明並覆蓋上傳執行檔..." -ForegroundColor Cyan
    & gh release edit $Tag --title $Title --notes-file $resolvedNotes
    & gh release upload $Tag $exePath --clobber
} else {
    Write-Host "正在建立新的 GitHub Release：$Tag ..." -ForegroundColor Cyan
    $createArgs = @(
        "release", "create", $Tag, $exePath,
        "--title", $Title,
        "--notes-file", $resolvedNotes
    )
    if ($Draft) {
        $createArgs += "--draft"
    }
    & gh @createArgs
}

Write-Host ""
Write-Host "發布完成！" -ForegroundColor Green
& gh release view $Tag --json url --jq .url
