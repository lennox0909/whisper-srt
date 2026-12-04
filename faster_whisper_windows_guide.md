將以下完整腳本覆蓋存為專案根目錄下的 **`build_intel_gpu.ps1`**，在原有的第 1～5 階段驗證通過後，會自動執行新增的**第 6 階段**，將打包好的程式資料夾壓縮為 `dist\mp4_to_srt_intel_gpu_YYYY-MM-DD.zip`。

```powershell
#Requires -Version 5.1
$ErrorActionPreference = "Stop"

# 1. 定位專案根目錄與必要路徑
$ProjectRoot = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $ProjectRoot

$VenvPython   = Join-Path $ProjectRoot "venv\Scripts\python.exe"
$SourceScript = Join-Path $ProjectRoot "mp4_to_srt_intel_gpu.py"
$AppName      = "mp4_to_srt_intel_gpu"
$DistRoot     = Join-Path $ProjectRoot "dist"
$DistAppDir   = Join-Path $DistRoot $AppName
$ExePath      = Join-Path $DistAppDir "$AppName.exe"
$InternalDir  = Join-Path $DistAppDir "_internal"

Write-Host "=== 1. 檢查 Python 3.12 虛擬環境 ===" -ForegroundColor Cyan
if (-not (Test-Path $VenvPython)) {
    Write-Host "[錯誤] 找不到虛擬環境：$VenvPython" -ForegroundColor Red
    Write-Host "請先執行 . .\setup_venv.ps1 建立 Python 3.12 虛擬環境。" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path $SourceScript)) {
    Write-Host "[錯誤] 找不到主程式：$SourceScript" -ForegroundColor Red
    exit 1
}

$PyVer = & $VenvPython --version 2>&1
Write-Host "使用 Python：$VenvPython ($PyVer)" -ForegroundColor Green

# 2. 檢查必要套件（缺少時自動以 venv 的 python.exe 補裝）
Write-Host "`n=== 2. 檢查 openvino_genai 與打包相依套件 ===" -ForegroundColor Cyan
$RequiredChecks = @(
    @{ Module = "openvino_genai"; Package = "openvino-genai" },
    @{ Module = "av";             Package = "av<19" },
    @{ Module = "opencc";         Package = "opencc-python-reimplemented" },
    @{ Module = "PyInstaller";    Package = "pyinstaller" }
)

$MissingPackages = @()
foreach ($item in $RequiredChecks) {
    $mod = $item.Module
    $null = & $VenvPython -c "import $mod" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[缺少] 模組 $mod，將補裝 $($item.Package)" -ForegroundColor Yellow
        $MissingPackages += $item.Package
    } else {
        Write-Host "[正常] 已偵測到模組 $mod" -ForegroundColor Green
    }
}

if ($MissingPackages.Count -gt 0) {
    Write-Host "正在安裝缺少的套件：$($MissingPackages -join ', ') ..." -ForegroundColor Cyan
    & $VenvPython -m pip install @MissingPackages
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[錯誤] 套件安裝失敗，已中止打包。" -ForegroundColor Red
        exit 1
    }
}

# 再次確認 openvino_genai 實際載入路徑
$OvGenAiPath = & $VenvPython -c "import openvino_genai; print(openvino_genai.__file__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[錯誤] 無法載入 openvino_genai：$OvGenAiPath" -ForegroundColor Red
    exit 1
}
Write-Host "openvino_genai 路徑：$OvGenAiPath" -ForegroundColor Green

# 3. 清理舊的打包暫存檔與輸出資料夾
Write-Host "`n=== 3. 清理舊的打包產物 ===" -ForegroundColor Cyan
$CleanTargets = @(
    (Join-Path $ProjectRoot "build"),
    $DistAppDir,
    (Join-Path $ProjectRoot "$AppName.spec")
)

foreach ($target in $CleanTargets) {
    if (Test-Path $target) {
        Remove-Item -Recurse -Force $target
        Write-Host "已刪除：$target" -ForegroundColor DarkGray
    }
}

# 4. 組合 PyInstaller 參數並執行打包
Write-Host "`n=== 4. 開始打包 $AppName.exe ===" -ForegroundColor Cyan
$PyiArgs = @(
    "-m", "PyInstaller",
    "--onedir",
    "--console",
    "--clean",
    "--name", $AppName,
    "--hidden-import", "openvino_genai",
    "--collect-data", "opencc",
    "--collect-all", "av",
    "--collect-all", "openvino",
    "--collect-all", "openvino_genai"
)

# 若環境中有安裝 openvino_tokenizers 則一併收錄，避免無謂警告
$null = & $VenvPython -c "import openvino_tokenizers" 2>&1
if ($LASTEXITCODE -eq 0) {
    $PyiArgs += @("--collect-all", "openvino_tokenizers")
    Write-Host "已偵測到 openvino_tokenizers，將一併收錄。" -ForegroundColor Green
}

$PyiArgs += $SourceScript

& $VenvPython @PyiArgs
if ($LASTEXITCODE -ne 0) {
    Write-Host "[錯誤] PyInstaller 打包失敗（Exit Code: $LASTEXITCODE）。" -ForegroundColor Red
    exit $LASTEXITCODE
}

# 5. 自動驗證打包產物
Write-Host "`n=== 5. 驗證打包結果 ===" -ForegroundColor Cyan
if (-not (Test-Path $ExePath)) {
    Write-Host "[錯誤] 找不到產出的執行檔：$ExePath" -ForegroundColor Red
    exit 1
}

$OvArtifacts = Get-ChildItem -Path $InternalDir -Filter "*openvino*" -ErrorAction SilentlyContinue
if (-not $OvArtifacts) {
    Write-Host "[警告] _internal 目錄內未找到 openvino 相關檔案，請檢查打包紀錄。" -ForegroundColor Yellow
} else {
    Write-Host "[正常] _internal 已收錄 OpenVINO 套件（共 $($OvArtifacts.Count) 個項目）。" -ForegroundColor Green
}

Write-Host "測試執行 --help ..." -ForegroundColor Cyan
& $ExePath --help
if ($LASTEXITCODE -ne 0) {
    Write-Host "[錯誤] 執行檔啟動測試失敗。" -ForegroundColor Red
    exit $LASTEXITCODE
}

# 6. 壓縮成帶日期的 ZIP 發布檔
Write-Host "`n=== 6. 壓縮發布用 ZIP 檔 ===" -ForegroundColor Cyan
$DateStamp = Get-Date -Format "yyyy-MM-dd"
$ZipName   = "${AppName}_${DateStamp}.zip"
$ZipPath   = Join-Path $DistRoot $ZipName

# 若同一天重複執行打包，先移除當日舊版 ZIP 避免衝突
if (Test-Path $ZipPath) {
    Remove-Item -Force $ZipPath
}

Write-Host "正在壓縮 $DistAppDir -> $ZipName ..." -ForegroundColor Cyan
Add-Type -AssemblyName System.IO.Compression.FileSystem
# 第四個參數 $true 代表保留最外層的 mp4_to_srt_intel_gpu 資料夾結構
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $DistAppDir,
    $ZipPath,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $true
)

$ZipSizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 2)

Write-Host "`n=== 打包、驗證與壓縮全部完成！ ===" -ForegroundColor Green
Write-Host "執行檔位置：$ExePath" -ForegroundColor White
Write-Host "發布壓縮檔：$ZipPath ($ZipSizeMB MB)" -ForegroundColor Green

```

### 新增功能說明

* **繞過 PowerShell 5.1 的 2 GB 壓縮上限**：由於 OpenVINO 函式庫體積較大，內建的 `Compress-Archive` 在 Windows PowerShell 5.1 下容易因記憶體限制報錯或速度緩慢；腳本改用 .NET 原生的 `[System.IO.Compression.ZipFile]::CreateFromDirectory()`，壓縮速度更快且無檔案大小限制。
* **解壓縮保留完整資料夾層級**：傳入 `$true`（`includeBaseDirectory`），確保其他電腦解壓縮該 `.zip` 時會產生完整的 `mp4_to_srt_intel_gpu\` 資料夾，不會把 `.exe` 和 `_internal` 散落在目標路徑下。
* **自動避開 Git 追蹤與同日覆蓋**：輸出路徑直接放在 `dist\` 目錄內（例如 `dist\mp4_to_srt_intel_gpu_2026-12-03.zip`），受既有的 `.gitignore` 規則排除；若同一天執行多次腳本會自動覆蓋當日舊檔。

存檔後記得轉成 **UTF-8 with BOM** 再執行（或貼上以下一行指令直接轉檔並啟動打包）：

```powershell
$c = Get-Content -Path .\build_intel_gpu.ps1 -Raw -Encoding UTF8; [System.IO.File]::WriteAllText("$PWD\build_intel_gpu.ps1", $c, [System.Text.UTF8Encoding]::new($true)); .\build_intel_gpu.ps1

```

需要我幫你補寫一份同樣結構的 `build_cpu.ps1`（打包 CPU／NVIDIA 版的 `mp4_to_srt.exe` 並自動壓縮日期 ZIP），或把這支腳本更新進 `faster_whisper_windows_guide.md` 嗎？