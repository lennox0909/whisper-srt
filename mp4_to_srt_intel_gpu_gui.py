from __future__ import annotations

import ctypes
import io
import os
import queue
import subprocess
import sys
import threading
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Optional

# 在無主控台視窗 (--windowed) 模式下，防止 sys.stdout / sys.stderr 為 None 造成套件報錯
class _NullStream(io.TextIOBase):
    def write(self, s: str) -> int:
        return len(s)

    def flush(self) -> None:
        pass


if sys.stdout is None:
    sys.stdout = _NullStream()
if sys.stderr is None:
    sys.stderr = _NullStream()

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

from whisper_intel_core import (  # noqa: E402
    DEVICE_OPTIONS,
    LANGUAGE_OPTIONS,
    MODEL_DESCRIPTIONS,
    OPENCC_OPTIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    IntelWhisperEngine,
    collect_media_files,
    get_default_cache_dir,
    setup_frozen_dll_paths,
)

APP_TITLE = "Whisper SRT 轉錄工具 — Intel GPU (OpenVINO)"
APP_VERSION = "1.0.0"


def enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def open_folder_in_explorer(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(folder))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


def enable_windows_drag_and_drop(widget: tk.Misc, on_drop) -> Optional[object]:
    """使用原生 Win32 WM_DROPFILES 啟用 Windows 檔案總管拖曳（支援 Unicode 中文路徑與資料夾，免額外套件）"""
    if sys.platform != "win32":
        return None

    try:
        from ctypes import wintypes

        GWLP_WNDPROC = -4
        WM_DROPFILES = 0x0233
        WM_COPYGLOBALDATA = 0x0049
        MSGFLT_ALLOW = 1

        shell32 = ctypes.windll.shell32
        user32 = ctypes.windll.user32

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragFinish.restype = None

        set_window_long_ptr = (
            user32.SetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else user32.SetWindowLongW
        )
        set_window_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        set_window_long_ptr.restype = ctypes.c_void_p

        user32.CallWindowProcW.argtypes = [
            ctypes.c_void_p,
            wintypes.HWND,
            wintypes.UINT,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        ]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t

        widget.update_idletasks()
        hwnd = widget.winfo_id()
        if not hwnd:
            return None

        shell32.DragAcceptFiles(hwnd, True)

        # 允許在系統管理員權限視窗中接收來自一般檔案總管的拖曳事件
        try:
            user32.ChangeWindowMessageFilterEx.argtypes = [
                wintypes.HWND,
                wintypes.UINT,
                wintypes.DWORD,
                ctypes.c_void_p,
            ]
            user32.ChangeWindowMessageFilterEx.restype = wintypes.BOOL
            user32.ChangeWindowMessageFilterEx(hwnd, WM_DROPFILES, MSGFLT_ALLOW, None)
            user32.ChangeWindowMessageFilterEx(hwnd, WM_COPYGLOBALDATA, MSGFLT_ALLOW, None)
        except Exception:
            pass

        wndproc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            wintypes.HWND,
            wintypes.UINT,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        )

        old_wndproc: list[ctypes.c_void_p] = [None]

        def _wndproc(h: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_DROPFILES:
                hdrop = ctypes.c_void_p(wparam)
                try:
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    dropped: list[str] = []
                    for i in range(count):
                        length = shell32.DragQueryFileW(hdrop, i, None, 0)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            shell32.DragQueryFileW(hdrop, i, buf, length + 1)
                            dropped.append(buf.value)
                finally:
                    shell32.DragFinish(hdrop)
                if dropped:
                    widget.after(0, on_drop, dropped)
                return 0
            return user32.CallWindowProcW(old_wndproc[0], h, msg, wparam, lparam)

        new_wndproc = wndproc_type(_wndproc)
        prev = set_window_long_ptr(hwnd, GWLP_WNDPROC, ctypes.cast(new_wndproc, ctypes.c_void_p))
        if not prev:
            return None
        old_wndproc[0] = prev
        # 回傳參照供呼叫端保存，避免被 GC 回收造成存取違規
        return new_wndproc
    except Exception:
        return None


class WhisperIntelGUI(tk.Tk):
    def __init__(self, initial_paths: Optional[list[str]] = None) -> None:
        super().__init__()
        self.title(f"{APP_TITLE} v{APP_VERSION}")
        self.geometry("920x740")
        self.minsize(780, 620)

        self._engine = IntelWhisperEngine()
        self._cache_dir = get_default_cache_dir(prefer_local=False)
        self._files: list[Path] = []
        self._last_output_dir: Optional[Path] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._event_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._is_running = False
        self._dnd_hooks: list[object] = []

        # 下拉選單「顯示名稱 -> 實際鍵值」對照表
        self._model_label_to_key = {label: key for key, label in MODEL_DESCRIPTIONS.items()}
        self._opencc_label_to_key = {label: key for key, label in OPENCC_OPTIONS.items()}
        self._lang_label_to_key = {label: key for key, (label, _) in LANGUAGE_OPTIONS.items()}

        self._setup_style()
        self._build_ui()
        self._setup_drag_and_drop()

        if initial_paths:
            self._handle_dropped_paths(initial_paths)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll_events)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        preferred_themes = ("vista", "xpnative", "clam", "default")
        available = style.theme_names()
        for theme in preferred_themes:
            if theme in available:
                style.theme_use(theme)
                break

        base_font = ("Microsoft JhengHei UI", 10) if sys.platform == "win32" else ("Sans", 10)
        title_font = ("Microsoft JhengHei UI", 14, "bold") if sys.platform == "win32" else ("Sans", 14, "bold")
        sub_font = ("Microsoft JhengHei UI", 9) if sys.platform == "win32" else ("Sans", 9)
        section_font = ("Microsoft JhengHei UI", 10, "bold") if sys.platform == "win32" else ("Sans", 10, "bold")

        self.option_add("*Font", base_font)
        style.configure("Title.TLabel", font=title_font)
        style.configure("Subtitle.TLabel", font=sub_font, foreground="#555555")
        style.configure("TLabelframe.Label", font=section_font)
        style.configure("Accent.TButton", padding=(16, 6))

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=14)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(3, weight=1)

        # 標題區
        header = ttk.Frame(container)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.columnconfigure(0, weight=1)

        ttk.Label(header, text=APP_TITLE, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="延續 mp4_to_srt_intel_gpu.py ｜ 支援 Intel 內顯 / Arc GPU (OpenVINO GenAI) 批次轉錄繁體中文 SRT 字幕",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        # 1. 影音來源區
        self.src_frame = ttk.LabelFrame(container, text="1. 選擇影片／音訊檔案（支援直接拖曳檔案或資料夾）", padding=10)
        self.src_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.src_frame.columnconfigure(0, weight=1)

        btn_bar = ttk.Frame(self.src_frame)
        btn_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.btn_add_files = ttk.Button(btn_bar, text="新增影片／音訊...", command=self._on_add_files)
        self.btn_add_files.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_add_folder = ttk.Button(btn_bar, text="新增資料夾...", command=self._on_add_folder)
        self.btn_add_folder.pack(side=tk.LEFT, padx=(0, 6))

        self.var_recursive = tk.BooleanVar(value=False)
        self.chk_recursive = ttk.Checkbutton(btn_bar, text="包含子資料夾", variable=self.var_recursive)
        self.chk_recursive.pack(side=tk.LEFT, padx=(4, 12))

        self.btn_remove = ttk.Button(btn_bar, text="移除選取", command=self._on_remove_selected)
        self.btn_remove.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_clear = ttk.Button(btn_bar, text="清空清單", command=self._on_clear_files)
        self.btn_clear.pack(side=tk.LEFT)

        self.var_file_count = tk.StringVar(value="共 0 個檔案")
        ttk.Label(btn_bar, textvariable=self.var_file_count, style="Subtitle.TLabel").pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self.src_frame)
        list_frame.grid(row=1, column=0, sticky="ew")
        list_frame.columnconfigure(0, weight=1)

        self.file_listbox = tk.Listbox(list_frame, height=5, selectmode=tk.EXTENDED, activestyle="none")
        self.file_listbox.grid(row=0, column=0, sticky="ew")
        list_scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.file_listbox.yview)
        list_scroll.grid(row=0, column=1, sticky="ns")
        self.file_listbox.configure(yscrollcommand=list_scroll.set)

        ttk.Label(
            self.src_frame,
            text="提示：可直接從檔案總管拖曳影片／音訊檔案或資料夾到上方清單中（支援 .mp4 / .mkv / .mov / .avi / .webm / .mp3 / .wav / .m4a）",
            style="Subtitle.TLabel",
        ).grid(row=2, column=0, sticky="w", pady=(6, 0))

        # 2. 轉錄設定區
        opt_frame = ttk.LabelFrame(container, text="2. 轉錄參數設定", padding=10)
        opt_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        opt_frame.columnconfigure(1, weight=1)
        opt_frame.columnconfigure(3, weight=1)

        # Row 0: 模型 & 裝置
        ttk.Label(opt_frame, text="Whisper 模型：").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=4)
        self.var_model = tk.StringVar(value=MODEL_DESCRIPTIONS["large-v3-turbo"])
        self.cmb_model = ttk.Combobox(
            opt_frame,
            textvariable=self.var_model,
            values=list(MODEL_DESCRIPTIONS.values()),
            state="readonly",
        )
        self.cmb_model.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=4)

        ttk.Label(opt_frame, text="運算裝置：").grid(row=0, column=2, sticky="w", padx=(0, 6), pady=4)
        self.var_device = tk.StringVar(value="GPU")
        self.cmb_device = ttk.Combobox(
            opt_frame,
            textvariable=self.var_device,
            values=DEVICE_OPTIONS,
            state="readonly",
        )
        self.cmb_device.grid(row=0, column=3, sticky="ew", pady=4)

        # Row 1: 繁簡轉換 & 語言
        ttk.Label(opt_frame, text="繁簡轉換：").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=4)
        self.var_opencc = tk.StringVar(value=OPENCC_OPTIONS["s2twp"])
        self.cmb_opencc = ttk.Combobox(
            opt_frame,
            textvariable=self.var_opencc,
            values=list(OPENCC_OPTIONS.values()),
            state="readonly",
        )
        self.cmb_opencc.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=4)

        ttk.Label(opt_frame, text="辨識語言：").grid(row=1, column=2, sticky="w", padx=(0, 6), pady=4)
        self.var_language = tk.StringVar(value=LANGUAGE_OPTIONS["zh"][0])
        self.cmb_language = ttk.Combobox(
            opt_frame,
            textvariable=self.var_language,
            values=[label for label, _ in LANGUAGE_OPTIONS.values()],
            state="readonly",
        )
        self.cmb_language.grid(row=1, column=3, sticky="ew", pady=4)

        # Row 2: 每段字數 & 輸出資料夾
        ttk.Label(opt_frame, text="每段最大字數：").grid(row=2, column=0, sticky="w", padx=(0, 6), pady=4)
        chars_frame = ttk.Frame(opt_frame)
        chars_frame.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=4)

        self.var_max_chars = tk.IntVar(value=20)
        self.spn_max_chars = ttk.Spinbox(
            chars_frame,
            from_=0,
            to=200,
            textvariable=self.var_max_chars,
            width=8,
        )
        self.spn_max_chars.pack(side=tk.LEFT)
        ttk.Label(chars_frame, text="（預設 20，設為 0 則不自動分段）", style="Subtitle.TLabel").pack(
            side=tk.LEFT, padx=(6, 0)
        )

        ttk.Label(opt_frame, text="輸出資料夾：").grid(row=2, column=2, sticky="w", padx=(0, 6), pady=4)
        out_frame = ttk.Frame(opt_frame)
        out_frame.grid(row=2, column=3, sticky="ew", pady=4)
        out_frame.columnconfigure(0, weight=1)

        self.var_output_dir = tk.StringVar(value="")
        self.ent_output_dir = ttk.Entry(out_frame, textvariable=self.var_output_dir)
        self.ent_output_dir.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_browse_out = ttk.Button(out_frame, text="瀏覽", width=6, command=self._on_browse_output)
        self.btn_browse_out.grid(row=0, column=1, padx=(0, 4))
        self.btn_reset_out = ttk.Button(out_frame, text="同原檔", width=7, command=lambda: self.var_output_dir.set(""))
        self.btn_reset_out.grid(row=0, column=2)

        # 3. 進度與日誌區
        log_frame = ttk.LabelFrame(container, text="3. 執行狀態與即時字幕", padding=10)
        log_frame.grid(row=3, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(2, weight=1)

        ctrl_bar = ttk.Frame(log_frame)
        ctrl_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.btn_start = ttk.Button(
            ctrl_bar,
            text="開始轉錄",
            style="Accent.TButton",
            command=self._on_start,
        )
        self.btn_start.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_stop = ttk.Button(ctrl_bar, text="停止", command=self._on_stop, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_open_output = ttk.Button(ctrl_bar, text="開啟輸出資料夾", command=self._on_open_output)
        self.btn_open_output.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_open_cache = ttk.Button(ctrl_bar, text="開啟快取資料夾", command=self._on_open_cache)
        self.btn_open_cache.pack(side=tk.LEFT)

        ttk.Button(ctrl_bar, text="清空日誌", command=self._on_clear_log).pack(side=tk.RIGHT)
        ttk.Button(ctrl_bar, text="複製日誌", command=self._on_copy_log).pack(side=tk.RIGHT, padx=(0, 6))

        status_row = ttk.Frame(log_frame)
        status_row.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        status_row.columnconfigure(0, weight=1)

        self.var_status = tk.StringVar(value="就緒。請選擇 MP4 或其他影音檔案後點擊「開始轉錄」。")
        ttk.Label(status_row, textvariable=self.var_status).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.progress = ttk.Progressbar(status_row, mode="determinate", maximum=100, value=0)
        self.progress.grid(row=1, column=0, sticky="ew")

        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            wrap=tk.WORD,
            state=tk.DISABLED,
            font=mono_font,
            height=12,
        )
        self.log_text.grid(row=2, column=0, sticky="nsew")

    # ------------------------------------------------------------------
    # 拖曳與檔案清單操作
    # ------------------------------------------------------------------
    def _setup_drag_and_drop(self) -> None:
        self.file_listbox.bind("<Delete>", lambda _event: self._on_remove_selected())
        for target in (self.file_listbox, self.src_frame, self):
            hook = enable_windows_drag_and_drop(target, self._handle_dropped_paths)
            if hook is not None:
                self._dnd_hooks.append(hook)

    def _handle_dropped_paths(self, raw_paths: list[str]) -> None:
        if self._is_running:
            self.var_status.set("轉錄進行中，請等目前任務結束後再拖曳新增檔案。")
            return

        ext_set = {e.lower() for e in SUPPORTED_MEDIA_EXTENSIONS}
        added: list[Path] = []
        skipped: list[str] = []
        empty_dirs: list[str] = []

        for raw in raw_paths:
            p = Path(raw)
            if not p.exists():
                continue
            if p.is_dir():
                found = collect_media_files(
                    p,
                    recursive=self.var_recursive.get(),
                    extensions=SUPPORTED_MEDIA_EXTENSIONS,
                )
                if found:
                    added.extend(found)
                else:
                    empty_dirs.append(p.name)
            elif p.is_file():
                if p.suffix.lower() in ext_set:
                    added.append(p)
                else:
                    skipped.append(p.name)

        if added:
            self._append_files(added)
            self.var_status.set(f"已透過拖曳加入檔案（目前清單共 {len(self._files)} 個檔案）。")
        if skipped:
            self._append_log(f"已略過不支援格式的檔案：{', '.join(skipped)}")
        if empty_dirs:
            hint = "（若檔案位於子資料夾內，請勾選「包含子資料夾」後再拖曳）" if not self.var_recursive.get() else ""
            self._append_log(f"拖曳的資料夾中找不到支援的影音檔：{', '.join(empty_dirs)}{hint}")

    def _append_files(self, new_files: list[Path]) -> None:
        existing = {p.resolve() for p in self._files}
        count_added = 0
        for p in new_files:
            rp = p.resolve()
            if rp not in existing:
                existing.add(rp)
                self._files.append(p)
                self.file_listbox.insert(tk.END, str(p))
                count_added += 1
        self.var_file_count.set(f"共 {len(self._files)} 個檔案")
        if count_added:
            self._append_log(f"已加入 {count_added} 個檔案（清單總計 {len(self._files)} 個）。")

    def _on_add_files(self) -> None:
        patterns = " ".join(f"*{ext}" for ext in SUPPORTED_MEDIA_EXTENSIONS)
        paths = filedialog.askopenfilenames(
            title="選擇影片或音訊檔案",
            filetypes=[
                ("支援的影音檔", patterns),
                ("MP4 影片", "*.mp4"),
                ("所有檔案", "*.*"),
            ],
        )
        if paths:
            self._append_files([Path(p) for p in paths])

    def _on_add_folder(self) -> None:
        folder = filedialog.askdirectory(title="選擇包含影片的資料夾")
        if not folder:
            return
        found = collect_media_files(
            Path(folder),
            recursive=self.var_recursive.get(),
            extensions=SUPPORTED_MEDIA_EXTENSIONS,
        )
        if not found:
            messagebox.showinfo("找不到影音檔", f"在所選資料夾中找不到支援的影音檔案：\n{folder}")
            return
        self._append_files(found)

    def _on_remove_selected(self) -> None:
        indices = list(self.file_listbox.curselection())
        if not indices:
            return
        for idx in reversed(indices):
            self.file_listbox.delete(idx)
            del self._files[idx]
        self.var_file_count.set(f"共 {len(self._files)} 個檔案")

    def _on_clear_files(self) -> None:
        self._files.clear()
        self.file_listbox.delete(0, tk.END)
        self.var_file_count.set("共 0 個檔案")

    def _on_browse_output(self) -> None:
        folder = filedialog.askdirectory(title="選擇 SRT 字幕輸出資料夾")
        if folder:
            self.var_output_dir.set(folder)

    # ------------------------------------------------------------------
    # 日誌與資料夾工具
    # ------------------------------------------------------------------
    def _append_log(self, message: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_clear_log(self) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_copy_log(self) -> None:
        content = self.log_text.get("1.0", tk.END).strip()
        if not content:
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self.var_status.set("已將日誌內容複製到剪貼簿。")

    def _on_open_output(self) -> None:
        custom_out = self.var_output_dir.get().strip()
        if custom_out:
            target = Path(custom_out)
        elif self._last_output_dir and self._last_output_dir.exists():
            target = self._last_output_dir
        elif self._files:
            target = self._files[0].parent
        else:
            messagebox.showinfo("提示", "尚未指定輸出資料夾或影片檔案。")
            return
        open_folder_in_explorer(target)

    def _on_open_cache(self) -> None:
        open_folder_in_explorer(self._cache_dir)

    # ------------------------------------------------------------------
    # 執行與背景執行緒控制
    # ------------------------------------------------------------------
    def _set_controls_enabled(self, enabled: bool) -> None:
        state = tk.NORMAL if enabled else tk.DISABLED
        readonly_state = "readonly" if enabled else tk.DISABLED

        for w in (
            self.btn_add_files,
            self.btn_add_folder,
            self.chk_recursive,
            self.btn_remove,
            self.btn_clear,
            self.spn_max_chars,
            self.ent_output_dir,
            self.btn_browse_out,
            self.btn_reset_out,
            self.btn_start,
        ):
            w.configure(state=state)

        for cmb in (self.cmb_model, self.cmb_device, self.cmb_opencc, self.cmb_language):
            cmb.configure(state=readonly_state)

        self.btn_stop.configure(state=tk.DISABLED if enabled else tk.NORMAL)

    def _on_start(self) -> None:
        if self._is_running:
            return
        if not self._files:
            messagebox.showwarning("尚未選擇檔案", "請先新增至少一個影片或音訊檔案。")
            return

        try:
            max_chars = int(self.var_max_chars.get())
            if max_chars < 0:
                raise ValueError
        except (ValueError, tk.TclError):
            messagebox.showerror("參數錯誤", "每段最大字數必須為 0 以上的整數。")
            return

        model_key = self._model_label_to_key[self.var_model.get()]
        device = self.var_device.get()
        opencc_mode = self._opencc_label_to_key[self.var_opencc.get()]
        language_key = self._lang_label_to_key[self.var_language.get()]
        custom_out = self.var_output_dir.get().strip()
        output_dir = Path(custom_out) if custom_out else None

        files_snapshot = list(self._files)
        self._stop_event.clear()
        self._is_running = True
        self._set_controls_enabled(False)

        self.progress.configure(mode="indeterminate", maximum=100, value=0)
        self.progress.start(12)
        self._append_log("=" * 60)
        self._append_log(
            f"開始任務：共 {len(files_snapshot)} 個檔案 | 模型={model_key} | 裝置={device} | "
            f"繁簡={opencc_mode} | 語言={language_key} | 最大字數={max_chars}"
        )

        self._worker_thread = threading.Thread(
            target=self._run_worker,
            args=(files_snapshot, model_key, device, opencc_mode, max_chars, language_key, output_dir),
            daemon=True,
        )
        self._worker_thread.start()

    def _on_stop(self) -> None:
        if not self._is_running:
            return
        self._stop_event.set()
        self.btn_stop.configure(state=tk.DISABLED)
        self.var_status.set("正在停止（將於目前檔案完成後中止）...")
        self._append_log("已請求停止：若目前檔案正在推論，將於該檔案結束後停止後續檔案。")

    def _run_worker(
        self,
        files: list[Path],
        model_key: str,
        device: str,
        opencc_mode: str,
        max_chars: int,
        language_key: str,
        output_dir: Optional[Path],
    ) -> None:
        try:
            generated = self._engine.transcribe_files(
                video_files=files,
                model_key=model_key,
                device=device,
                opencc_mode=opencc_mode,
                max_chars=max_chars,
                language_key=language_key,
                output_dir=output_dir,
                cache_dir=self._cache_dir,
                stop_event=self._stop_event,
                on_log=lambda msg: self._event_queue.put(("log", msg)),
                on_status=lambda msg: self._event_queue.put(("status", msg)),
                on_progress=lambda cur, tot: self._event_queue.put(("progress", (cur, tot))),
                on_subtitle=lambda line: self._event_queue.put(("log", line)),
            )
            self._event_queue.put(("done", generated))
        except Exception as exc:
            tb = traceback.format_exc()
            self._event_queue.put(("error", (str(exc), tb)))

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self._event_queue.get_nowait()
                if kind == "log":
                    self._append_log(str(payload))
                elif kind == "status":
                    self.var_status.set(str(payload))
                elif kind == "progress":
                    cur, tot = payload  # type: ignore[misc]
                    self.progress.stop()
                    self.progress.configure(mode="determinate", maximum=max(1, tot), value=cur)
                elif kind == "done":
                    generated: list[Path] = payload  # type: ignore[assignment]
                    self._finish_task(generated, error=None)
                elif kind == "error":
                    err_msg, tb = payload  # type: ignore[misc]
                    self._append_log("\n[錯誤詳細資訊]\n" + tb)
                    self._finish_task([], error=err_msg)
        except queue.Empty:
            pass
        finally:
            self.after(100, self._poll_events)

    def _finish_task(self, generated: list[Path], error: Optional[str]) -> None:
        self.progress.stop()
        self._is_running = False
        self._set_controls_enabled(True)

        if error is not None:
            self.progress.configure(mode="determinate", maximum=100, value=0)
            self.var_status.set(f"轉錄失敗：{error}")
            messagebox.showerror("轉錄發生錯誤", f"執行過程發生錯誤：\n\n{error}\n\n詳細資訊已記錄於下方日誌區。")
            return

        if generated:
            self._last_output_dir = generated[-1].parent

        if self._stop_event.is_set():
            self.var_status.set(f"已中止。已完成 {len(generated)} 個檔案。")
            self._append_log(f"\n任務已中止，共完成 {len(generated)} 個 SRT 檔案。")
        else:
            self.progress.configure(mode="determinate", maximum=100, value=100)
            self.var_status.set(f"全部完成！共產出 {len(generated)} 個 SRT 字幕檔。")
            self._append_log(f"\n全部完成！共產出 {len(generated)} 個 SRT 字幕檔。")
            messagebox.showinfo("轉錄完成", f"已完成轉錄，共產出 {len(generated)} 個 SRT 字幕檔！")

    def _on_close(self) -> None:
        if self._is_running:
            if not messagebox.askyesno("確認關閉", "目前仍有轉錄任務執行中，確定要強制關閉視窗嗎？"):
                return
            self._stop_event.set()
        self.destroy()


def main() -> None:
    setup_frozen_dll_paths()
    enable_windows_dpi_awareness()
    app = WhisperIntelGUI(initial_paths=sys.argv[1:])
    app.mainloop()


if __name__ == "__main__":
    main()
