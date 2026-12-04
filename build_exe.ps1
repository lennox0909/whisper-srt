param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"

Write-Host "=== Whisper SRT (Intel GPU GUI) Windows 單一執行檔打包腳本 ===" -ForegroundColor Cyan

# 1. 確保已建立並啟用 Python 3.12 虛擬環境
$venvPython = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "尚未找到 venv，將自動執行 setup_venv.ps1 建立 Python 3.12 環境..." -ForegroundColor Yellow
    . (Join-Path $PSScriptRoot "setup_venv.ps1")
} else {
    $activateScript = Join-Path $PSScriptRoot "venv\Scripts\Activate.ps1"
    . $activateScript
}

Write-Host "目前使用 Python：$(python --version)" -ForegroundColor Green

# 2. 安裝執行與打包所需套件
if (-not $SkipInstall) {
    Write-Host "正在安裝 Intel GPU GUI 與 PyInstaller 套件..." -ForegroundColor Cyan
    python -m pip install --upgrade pip
    pip install -r (Join-Path $PSScriptRoot "requirements-intel-gui.txt")
}

# 3. 從 app_config.yml 讀取執行檔名稱並以 PyInstaller 打包為單一執行檔
$exeName = (& python -c "from app_config import load_app_config; print(load_app_config('app_config.yml')['build']['exe_name'])").Trim()
if (-not $exeName) {
    $exeName = "WhisperSRT-IntelGPU"
}
$specFile = Join-Path $PSScriptRoot "mp4_to_srt_intel_gpu_gui.spec"
Write-Host "正在使用 PyInstaller 打包單一執行檔：$exeName.exe（需時約 1～3 分鐘）..." -ForegroundColor Cyan
pyinstaller --clean --noconfirm $specFile

$exePath = Join-Path $PSScriptRoot "dist\$exeName.exe"
if (Test-Path $exePath) {
    $sizeMB = [math]::Round((Get-Item $exePath).Length / 1MB, 1)
    Write-Host ""
    Write-Host "打包完成！" -ForegroundColor Green
    Write-Host "單一執行檔位置：$exePath（大小：約 $sizeMB MB）" -ForegroundColor Green
    Write-Host "直接雙擊該 .exe 即可開啟圖形介面，首次執行會自動下載 OpenVINO 模型並編譯快取。" -ForegroundColor Cyan
} else {
    Write-Error "打包結束但找不到輸出檔案：$exePath"
}
