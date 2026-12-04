# UTF-8 with BOM 說明（Windows PowerShell 5.1 必看）

**UTF-8 with BOM（含位元組順序記號的 UTF-8）**，是在標準 UTF-8 檔案的最開頭加上三個不可見位元組 **`0xEF 0xBB 0xBF`**（對應 Unicode 字元 `U+FEFF`）的編碼格式。

---

## BOM 的由來與在 UTF-8 中的用途

**BOM（Byte Order Mark，位元組順序記號）** 最初是為 UTF-16 與 UTF-32 設計的，用來告訴電腦這份檔案採用「大端序（Big-Endian）」還是「小端序（Little-Endian）」來排列位元組。

UTF-8 是以單位元組為基礎的編碼，**本身並不存在位元組順序問題**。因此，在 UTF-8 檔案開頭加上 BOM 的唯一目的，是當作**編碼簽章（Signature）**，明確告知作業系統或應用程式：「這份檔案是 UTF-8 編碼，不要用系統預設的舊編碼（例如繁體中文 Windows 的 Big5 / CP950）去猜測。」

---

## UTF-8 與 UTF-8 with BOM 比較

| 比較項目 | UTF-8（無 BOM） | UTF-8 with BOM |
| --- | --- | --- |
| **檔案開頭位元組** | 直接從文字內容開始 | 固定加上 `EF BB BF`（多佔 3 Bytes） |
| **Unicode 官方建議** | 強烈建議作為跨平台預設標準 | 僅在特定相容性需求時使用 |
| **跨平台相容性** | 極佳（Linux、macOS、網頁、程式語言皆支援） | 在 Linux/macOS 與部分工具中容易踩雷 |
| **Windows 舊程式辨識度** | 容易被誤判為 Big5 / ANSI 而變亂碼 | 能被正確識別為 UTF-8 |

---

## 什麼時候「必須」用 UTF-8 with BOM？

這類場景幾乎都與 **Windows 傳統軟體**有關：

* **Windows PowerShell 5.1 腳本（`.ps1`）**：PowerShell 5.1 預設會用系統語系（Big5）讀取沒有 BOM 的 `.ps1` 檔；只要腳本內含中文註解或字串，就必須存成 UTF-8 with BOM 才能避免亂碼與語法錯誤。（PowerShell 7+ 則已改為預設支援無 BOM 的 UTF-8。）
* **給 Microsoft Excel 直接雙擊開啟的 `.csv` 檔**：Windows 版 Excel 直接點開無 BOM 的 UTF-8 CSV 時，中文會變成亂碼；加上 BOM 後就能正常顯示繁體中文。
* **特定舊版 Windows 應用程式或記事本**：部分早期 Windows 工具仰賴 BOM 來區分 ANSI 與 UTF-8。

---

## 什麼時候「不該」用 UTF-8 with BOM？

除了上述 Windows 特定情境，現代開發幾乎都應使用**無 BOM 的 UTF-8**，否則容易引發以下問題：

* **Linux / macOS Shell 腳本（`.sh`）**：檔案第一行的 Shebang（如 `#!/bin/bash`）前面若多了三個隱藏位元組，系統會無法辨識直譯器路徑而執行失敗。
* **JSON 與資料交換格式**：依據 RFC 8259 標準，JSON 禁止包含 BOM，許多解析器（如 `JSON.parse()` 或嚴格模式的 API）遇到 BOM 會直接拋出語法錯誤。
* **網頁與程式原始碼（HTML、CSS、JS、PHP、Rust、Python 等）**：某些編譯器或伺服器端語言會把 BOM 當成一般輸出字元提前送出，造成異常。
* **純文字檔合併**：合併多個含 BOM 的檔案時，會把隱藏的 `U+FEFF` 字元夾進內文中段，導致字串比對異常。

---

## 如何檢查與轉換 BOM？

* **VS Code 轉換**：開啟 `.ps1` 檔 → 點擊右下角狀態列的 `UTF-8` → **透過編碼儲存（Save with Encoding）** → 選取 **UTF-8 with BOM** 並存檔。
* **PowerShell 檢查前 3 個位元組**（若開頭為 `EF BB BF` 即為 UTF-8 with BOM）：
  ```powershell
  Format-Hex .\setup_venv.ps1 | Select-Object -First 1
  ```
* **PowerShell 一行指令加上 BOM**：
  ```powershell
  $c = Get-Content -Path .\setup_venv.ps1 -Raw -Encoding UTF8
  [System.IO.File]::WriteAllText("$PWD\setup_venv.ps1", $c, [System.Text.UTF8Encoding]::new($true))
  ```
