param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

# 1. 確認系統已安裝 Python 3.12
try {
    $pyVer = & py -3.12 --version 2>&1
    Write-Host "偵測到 $pyVer" -ForegroundColor Green
} catch {
    Write-Error "找不到 Python 3.12，請先執行：winget install Python.Python.3.12，並重新開啟 VS Code。"
    return
}

# 2. 檢查現有 venv 是否為 Python 3.12，否則自動重建
$needCreate = $true
$venvDir = Join-Path $PSScriptRoot "venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"

if ((Test-Path $venvPython) -and (-not $Force)) {
    $existingVer = & $venvPython --version 2>&1
    if ($existingVer -match "Python 3\.12") {
        Write-Host "現有的虛擬環境已是 $existingVer，略過重建。" -ForegroundColor Cyan
        $needCreate = $false
    } else {
        Write-Host "偵測到舊虛擬環境版本為 $existingVer（非 3.12），將清除重建..." -ForegroundColor Yellow
    }
}

if ($needCreate) {
    if (Test-Path $venvDir) {
        Remove-Item -Recurse -Force $venvDir
    }
    Write-Host "正在使用 Python 3.12 建立虛擬環境..." -ForegroundColor Cyan
    & py -3.12 -m venv $venvDir
}

# 3. 自動產生／更新 .vscode/settings.json，讓 VS Code 自動套用此 Python 3.12 虛擬環境
$vscodeDir = Join-Path $PSScriptRoot ".vscode"
if (-not (Test-Path $vscodeDir)) {
    New-Item -ItemType Directory -Path $vscodeDir | Out-Null
}

$settingsPath = Join-Path $vscodeDir "settings.json"
$settingsObj = [ordered]@{}
if (Test-Path $settingsPath) {
    try {
        $existingJson = Get-Content $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $existingJson.PSObject.Properties) {
            $settingsObj[$prop.Name] = $prop.Value
        }
    } catch {
        Write-Host "既有的 settings.json 格式異常，將重新建立。" -ForegroundColor Yellow
    }
}

$settingsObj["python.defaultInterpreterPath"] = '${workspaceFolder}\venv\Scripts\python.exe'
$settingsObj["python.terminal.activateEnvironment"] = $true

$settingsObj | ConvertTo-Json -Depth 5 | Set-Content -Path $settingsPath -Encoding UTF8
Write-Host "已更新 VS Code 設定：$settingsPath" -ForegroundColor Green

# 4. 啟用虛擬環境
$activateScript = Join-Path $venvDir "Scripts\Activate.ps1"
. $activateScript

Write-Host "虛擬環境已啟用！目前 Python 版本：$(python --version)" -ForegroundColor Green
