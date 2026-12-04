## 版本說明

- 新增 Windows 圖形化介面（GUI）並打包為免安裝單一執行檔（`.exe`）。
- 支援 Intel 內顯（UHD / Iris Xe）與 Intel Arc GPU（OpenVINO GenAI）硬體加速。
- 支援從檔案總管直接拖曳單一／多個影音檔或整個資料夾（可勾選包含子資料夾）。
- 支援模型選擇（`large-v3-turbo` / `medium` / `small`）、裝置切換（`GPU` / `CPU` / `AUTO`）、OpenCC 繁簡轉換（預設 `s2twp` 台灣繁體與慣用詞）及字幕字數自動分段（預設 20 字）。
- 同一視窗連續轉檔自動沿用已載入模型，免重複編譯。

## 使用說明

1. 下載本頁下方 **Assets** 中的 `.exe` 執行檔，直接雙擊開啟（免安裝 Python 與 FFmpeg）。
2. 點擊「新增影片／音訊」或「新增資料夾」，或直接將檔案／資料夾拖曳到清單區。
3. 依需求調整模型、運算裝置、繁簡轉換、每段最大字數與輸出資料夾（留空代表輸出於原影片同資料夾）。
4. 點擊「開始轉錄」，完成後即可在指定位置取得 `.srt` 字幕檔。

## 注意事項

- **首次執行**：程式會自動從 Hugging Face 下載 OpenVINO 模型並於 Intel GPU 編譯快取（約需 1～3 分鐘），快取儲存於 `%LOCALAPPDATA%\WhisperSRT_IntelGPU\ov_cache`，第二次起即可快速啟動。
- **記憶體建議**：Intel 內顯共用系統記憶體，若電腦為 16GB RAM，建議關閉多餘瀏覽器分頁，或改選 `medium` / `small` 模型。
- **Windows Defender 提示**：因未購買程式碼簽章憑證，首次執行若出現 SmartScreen 警示，請點選「其他資訊」→「仍要執行」。
