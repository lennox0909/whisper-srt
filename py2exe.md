打包 `mp4_to_srt_intel_gpu.exe` 建議在專案的 Python 3.12 虛擬環境中使用 **PyInstaller 資料夾模式（`--onedir`）**，將 OpenVINO 執行期函式庫、PyAV 與 OpenCC 繁簡詞庫完整收錄，能避免每次啟動重複解壓縮與缺少 DLL 的問題。

### 完整打包步驟

1. **進入專案根目錄並啟用 Python 3.12 虛擬環境**
開啟 PowerShell 切換至專案根目錄，啟用虛擬環境並確認路徑正確（避免因資料夾搬移而誤用到系統預設的 Python 3.15）：
```powershell
cd "C:\Users\vghuser\Desktop\IT專案\whisper-srt"
.\venv\Scripts\Activate.ps1
(Get-Command python).Source
python --version

```


* *確認方式*：命令列開頭出現 `(venv)`，路徑指向目前專案資料夾內的 `venv\Scripts\python.exe`，且版本顯示 `Python 3.12.x`。


2. **確認必要套件與 PyInstaller 均已安裝**
確保 Intel GPU 推論引擎、PyAV（鎖定 18.x 避免參數不相容）、OpenCC 與打包工具都在此虛擬環境中：
```powershell
pip install openvino-genai "av<19" opencc-python-reimplemented pyinstaller

```


* *確認方式*：執行 `pyinstaller --version` 能正常印出版本號（例如 `6.x.x`），且沒有出現 `Fatal error in launcher` 錯誤。


3. **清理舊的打包暫存檔（重新打包時建議執行）**
若之前曾打包過，先清除舊的 `build`、`dist\mp4_to_srt_intel_gpu` 與 `.spec` 檔，避免殘留舊設定造成衝突：
```powershell
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue .\build, .\dist\mp4_to_srt_intel_gpu, .\mp4_to_srt_intel_gpu.spec

```


* *確認方式*：指令執行完成且無錯誤訊息，專案根目錄下不再有 `mp4_to_srt_intel_gpu.spec`。


4. **執行 PyInstaller 打包指令**
使用 `--collect-data` 與 `--collect-all` 將 OpenVINO GenAI、FFmpeg／PyAV 與 OpenCC 詞庫一併封裝：
```powershell
pyinstaller --onedir --console --clean --name mp4_to_srt_intel_gpu `
  --collect-data opencc `
  --collect-all av `
  --collect-all openvino `
  --collect-all openvino_genai `
  mp4_to_srt_intel_gpu.py

```


* *確認方式*：終端機最後出現 `Building COLLECT COLLECT-00.toc completed successfully.`，且產生 `dist\mp4_to_srt_intel_gpu\mp4_to_srt_intel_gpu.exe`。


5. **退出虛擬環境並獨立驗證執行檔**
先退出 `(venv)` 以確保執行檔完全不依賴本機 Python，接著在 PowerShell 中加上 `.\` 前綴進行測試：
```powershell
deactivate
.\dist\mp4_to_srt_intel_gpu\mp4_to_srt_intel_gpu.exe --help

```


確認參數說明正常後，可再實測轉檔一支短影片：
```powershell
.\dist\mp4_to_srt_intel_gpu\mp4_to_srt_intel_gpu.exe "C:\影片路徑\test.mp4" --max-chars 20

```


* *確認方式*：終端機正常印出參數說明並順利產生對應的 `.srt` 檔，沒有出現 `ModuleNotFoundError` 或缺少 DLL 的提示。



---

### 部署與維護注意事項

* **搬移至其他電腦時需複製整個資料夾**：請壓縮並複製整個 `dist\mp4_to_srt_intel_gpu\` 目錄（包含裡面的 `_internal` 子資料夾），不能只單獨複製 `mp4_to_srt_intel_gpu.exe`。
* **模型與快取不包進執行檔**：OpenVINO Whisper 模型權重與編譯快取（`ov_cache`）會在目標電腦首次執行時自動下載與建立，執行前請保留足夠的系統記憶體與磁碟空間。
* **單一檔案模式（`--onefile`）取捨**：若改用 `--onefile` 雖只會產出單一 `.exe`，但因 OpenVINO 函式庫體積龐大，每次啟動都會多花 10～20 秒解壓縮且較易被防毒軟體誤報，實務上仍以 `--onedir` 為主。
* **Git 版本控制排除**：確認專案的 `.gitignore` 已加入 `build/`、`dist/` 與 `*.spec`，避免將數百 MB 的打包產物推上 Git。
* **中文路徑異常備案**：若在 `IT專案` 路徑下打包時遇到編碼或路徑讀取錯誤，將專案暫時複製到純英文路徑（如 `C:\whisper-srt`）重建 `venv` 後再打包即可排除。