"""ToolBox: フォーマット変換 & QRコード生成 & URL短縮を1つにまとめたツール"""
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

import ttkbootstrap as tb
from PIL import Image, ImageGrab, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD

from notify import notify
from av_converter import (
    AUDIO_OUTPUT_FORMATS,
    BIT_DEPTHS,
    BITRATES,
    LOSSY_FORMATS,
    SAMPLE_RATES,
    VIDEO_OUTPUT_FORMATS,
    ConversionError,
    convert_file,
    convert_to_gif,
    convert_video,
)
from image_tools import (
    IMAGE_OUTPUT_FORMATS,
    QUALITY_FORMATS,
    ImageConversionError,
    ResizeError,
    convert_image,
    resize_by_percent,
    resize_to_size,
)
from qr_tools import QR_SIZE_STEPS, SAVE_FORMATS, decode_qr_image, generate_qr_image, qr_size_label, save_qr_image
from url_shortener import ShortenError, looks_like_url, normalize_url, shorten_url

AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tiff", ".tif"}

GIF_FORMAT = "gif"
OUTPUT_FORMATS = list(dict.fromkeys(
    AUDIO_OUTPUT_FORMATS + VIDEO_OUTPUT_FORMATS + [GIF_FORMAT] + IMAGE_OUTPUT_FORMATS
))

DEFAULT_OUTPUT_DIR = Path.home() / "Downloads"

# Windows標準搭載で日本語の可読性が高いUIフォント
FONT_FAMILY = "Meiryo UI"


class ConverterPanel(ttk.Frame):
    """ファイル選択から変換までを担うタブ（音声・動画どちらも受け付ける）"""

    def __init__(self, parent, colors, accepted_extensions: set[str], dialog_filetypes):
        super().__init__(parent, padding=15)
        self.colors = colors
        self.accepted_extensions = accepted_extensions
        self.dialog_filetypes = dialog_filetypes

        self.files: list[Path] = []
        self.output_dir = tk.StringVar(value=str(DEFAULT_OUTPUT_DIR))
        self.event_queue: "queue.Queue[dict]" = queue.Queue()

        self._build_widgets()
        self.after(100, self._poll_queue)

    def _build_widgets(self):
        file_frame = ttk.LabelFrame(self, text="  📁  変換するファイル（音声・動画・画像／ドラッグ&ドロップ対応）", style="primary.TLabelframe", padding=10)
        file_frame.pack(fill="x", pady=(0, 12))

        content_row = ttk.Frame(file_frame)
        content_row.pack(fill="both", expand=True)

        # 点線っぽい枠でドロップ領域だと分かりやすくする
        self._drop_zone_border = self.colors.border
        self._drop_zone_highlight = self.colors.primary
        self._drop_zone = tk.Frame(content_row, bg=self._drop_zone_border, padx=2, pady=2)
        self._drop_zone.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._drop_zone.drop_target_register(DND_FILES)
        self._drop_zone.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self._drop_zone.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        self._drop_zone.dnd_bind("<<Drop>>", self._on_drop)

        self.file_listbox = tk.Listbox(
            self._drop_zone, height=5, selectmode=tk.EXTENDED, activestyle="none",
            bg=self.colors.inputbg, fg=self.colors.inputfg,
            selectbackground=self.colors.primary, selectforeground=self.colors.selectfg,
            highlightthickness=0, borderwidth=0,
        )
        self.file_listbox.pack(fill="both", expand=True)
        self.file_listbox.drop_target_register(DND_FILES)
        self.file_listbox.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self.file_listbox.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        self.file_listbox.dnd_bind("<<Drop>>", self._on_drop)

        self._empty_hint = ttk.Label(
            self.file_listbox, text="⬇  ここにファイルをドロップ\nまたは右のボタンから選択",
            style="secondary.TLabel", font=(FONT_FAMILY, 10), justify="center",
        )
        self._update_empty_hint()

        button_col = ttk.Frame(content_row)
        button_col.pack(side="left", fill="y")
        ttk.Button(button_col, text="ファイルを選択", style="primary.Outline.TButton", command=self._add_files).pack(fill="x", pady=2)
        ttk.Button(button_col, text="選択を削除", style="secondary.Outline.TButton", command=self._remove_selected).pack(fill="x", pady=2)
        ttk.Button(button_col, text="すべてクリア", style="danger.Outline.TButton", command=self._clear_files).pack(fill="x", pady=2)

        self.settings_frame = ttk.LabelFrame(self, text="  ⚙  変換設定", style="primary.TLabelframe", padding=8)
        settings_frame = self.settings_frame
        settings_frame.columnconfigure(1, weight=1)
        settings_frame.columnconfigure(3, weight=1)

        ttk.Label(settings_frame, text="出力フォーマット").grid(row=0, column=0, sticky="nw", padx=5, pady=3)
        self.format_var = tk.StringVar(value=OUTPUT_FORMATS[0])
        self.format_buttons_frame = ttk.Frame(settings_frame)
        self.format_buttons_frame.grid(row=0, column=1, columnspan=3, sticky="w", padx=5, pady=3)
        self._build_format_buttons(OUTPUT_FORMATS)

        self.sample_rate_label = ttk.Label(settings_frame, text="サンプリングレート")
        self.sample_rate_label.grid(row=1, column=0, sticky="w", padx=5, pady=3)
        self.sample_rate_var = tk.StringVar(value=SAMPLE_RATES[0])
        self.sample_rate_combo = ttk.Combobox(
            settings_frame, textvariable=self.sample_rate_var, values=SAMPLE_RATES,
            state="readonly", width=12,
        )
        self.sample_rate_combo.grid(row=1, column=1, sticky="w", padx=5, pady=3)

        self.bitrate_label = ttk.Label(settings_frame, text="ビットレート")
        self.bitrate_label.grid(row=1, column=2, sticky="w", padx=5, pady=3)
        self.bitrate_var = tk.StringVar(value=BITRATES[1])
        self.bitrate_combo = ttk.Combobox(
            settings_frame, textvariable=self.bitrate_var, values=BITRATES,
            state="readonly", width=12,
        )
        self.bitrate_combo.grid(row=1, column=3, sticky="w", padx=5, pady=3)

        self.bit_depth_label = ttk.Label(settings_frame, text="ビット深度")
        self.bit_depth_label.grid(row=2, column=0, sticky="w", padx=5, pady=3)
        self.bit_depth_var = tk.StringVar(value="16bit")
        self.bit_depth_combo = ttk.Combobox(
            settings_frame, textvariable=self.bit_depth_var, values=["16bit"],
            state="disabled", width=12,
        )
        self.bit_depth_combo.grid(row=2, column=1, sticky="w", padx=5, pady=3)

        self.quality_label = ttk.Label(settings_frame, text="画質")
        self.quality_label.grid(row=2, column=0, sticky="w", padx=5, pady=3)
        self.quality_var = tk.StringVar(value="90")
        self.quality_combo = ttk.Combobox(
            settings_frame, textvariable=self.quality_var,
            values=["100", "95", "90", "85", "80", "70", "60"],
            state="disabled", width=12,
        )
        self.quality_combo.grid(row=2, column=1, sticky="w", padx=5, pady=3)

        self._audio_only_widgets = [
            self.sample_rate_label, self.sample_rate_combo,
            self.bitrate_label, self.bitrate_combo,
            self.bit_depth_label, self.bit_depth_combo,
        ]
        self._image_only_widgets = [self.quality_label, self.quality_combo]

        ttk.Label(settings_frame, text="出力先フォルダ").grid(row=3, column=0, sticky="w", padx=5, pady=3)
        ttk.Entry(settings_frame, textvariable=self.output_dir).grid(
            row=3, column=1, columnspan=2, sticky="ew", padx=5, pady=3
        )
        ttk.Button(settings_frame, text="参照", style="secondary.Outline.TButton", command=self._choose_output_dir).grid(
            row=3, column=3, sticky="w", padx=5, pady=3
        )

        self._on_format_change()

        self.convert_button = ttk.Button(
            self, text="▶  変換開始", style="primary.TButton", command=self._start_conversion,
        )
        self.convert_button.pack(fill="x", ipady=6, pady=(0, 10))
        self._update_settings_visibility()

        self.status_var = tk.StringVar(value="待機中")
        ttk.Label(self, textvariable=self.status_var, style="secondary.TLabel").pack(anchor="w", pady=(0, 6))

        log_frame = ttk.LabelFrame(self, text="  📝  ログ", style="secondary.TLabelframe", padding=8)
        log_frame.pack(fill="both", expand=True)

        log_scrollbar = ttk.Scrollbar(log_frame)
        log_scrollbar.pack(side="right", fill="y")

        self.log_text = tk.Text(
            log_frame, height=10, state="disabled", relief="flat", borderwidth=0,
            bg=self.colors.inputbg, fg=self.colors.fg, insertbackground=self.colors.fg,
            font=(FONT_FAMILY, 10), yscrollcommand=log_scrollbar.set,
        )
        self.log_text.pack(fill="both", expand=True)
        log_scrollbar.config(command=self.log_text.yview)

    def _category_of(self, path: Path) -> str:
        ext = path.suffix.lower()
        if ext in IMAGE_EXTENSIONS:
            return "image"
        if ext in VIDEO_EXTENSIONS:
            return "video"
        return "audio"

    def _current_category(self) -> str | None:
        return self._category_of(self.files[0]) if self.files else None

    def _build_format_buttons(self, formats):
        for child in self.format_buttons_frame.winfo_children():
            child.destroy()
        max_cols = 6  # 動画カテゴリは選択肢が多いため、はみ出さないよう折り返す
        for i, fmt in enumerate(formats):
            row, col = divmod(i, max_cols)
            # style=文字列だと選択/非選択の色分けが登録されないため、
            # ttkbootstrap独自のbootstyleでToolbuttonスタイルを確実に構築させる
            tb.Radiobutton(
                self.format_buttons_frame, text=fmt, variable=self.format_var, value=fmt,
                bootstyle="primary-toolbutton", command=self._on_format_change,
            ).grid(row=row, column=col, padx=(0, 4), pady=2, sticky="w")

    def _set_widgets_visible(self, widgets, visible):
        for widget in widgets:
            if visible:
                widget.grid()
            else:
                widget.grid_remove()

    def _update_settings_visibility(self):
        if self.files:
            if not self.settings_frame.winfo_ismapped():
                self.settings_frame.pack(fill="x", pady=(0, 12), before=self.convert_button)
        else:
            self.settings_frame.pack_forget()

    def _update_format_options(self):
        self._update_settings_visibility()
        category = self._current_category()
        if category == "image":
            values = IMAGE_OUTPUT_FORMATS
        elif category == "video":
            values = AUDIO_OUTPUT_FORMATS + VIDEO_OUTPUT_FORMATS + [GIF_FORMAT]
        elif category == "audio":
            values = AUDIO_OUTPUT_FORMATS
        else:
            values = OUTPUT_FORMATS
        if self.format_var.get() not in values:
            self.format_var.set(values[0])
        self._build_format_buttons(values)
        self._on_format_change()

    def _on_format_change(self, _event=None):
        output_format = self.format_var.get()
        # 動画ソースから音声形式を選ぶ（音声抽出）場合も音声用の設定を出したいので、
        # 表示切り替えは「今のカテゴリ」ではなく「選ばれた出力形式」を基準にする
        is_audio_target = output_format in AUDIO_OUTPUT_FORMATS
        is_image_target = self._current_category() == "image"

        self._set_widgets_visible(self._audio_only_widgets, is_audio_target)
        self._set_widgets_visible(self._image_only_widgets, is_image_target)

        if is_audio_target:
            self.sample_rate_combo.config(state="readonly")
            is_lossy = output_format in LOSSY_FORMATS
            self.bitrate_combo.config(state="readonly" if is_lossy else "disabled")

            bit_depth_options = BIT_DEPTHS.get(output_format)
            if bit_depth_options:
                self.bit_depth_combo.config(state="readonly", values=bit_depth_options)
                if self.bit_depth_var.get() not in bit_depth_options:
                    self.bit_depth_var.set(bit_depth_options[0])
            else:
                self.bit_depth_combo.config(state="disabled")

        if is_image_target:
            self.quality_combo.config(state="readonly" if output_format in QUALITY_FORMATS else "disabled")

    def _on_drag_enter(self, event):
        self._drop_zone.config(bg=self._drop_zone_highlight)
        return event.action

    def _on_drag_leave(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        return event.action

    def _on_drop(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        dropped_paths = self.tk.splitlist(event.data)
        category = self._current_category()
        added, skipped_ext, skipped_category = 0, 0, 0
        for raw_path in dropped_paths:
            path = Path(raw_path)
            if path.suffix.lower() not in self.accepted_extensions:
                skipped_ext += 1
                continue
            file_category = self._category_of(path)
            if category is not None and file_category != category:
                skipped_category += 1
                continue
            if path not in self.files:
                self.files.append(path)
                self.file_listbox.insert(tk.END, path.name)
                added += 1
                category = file_category
        if skipped_ext:
            self._log(f"{skipped_ext}件は対応していない拡張子のためスキップしました")
        if skipped_category:
            self._log(f"{skipped_category}件は追加済みのファイルと種類（音声/動画/画像）が異なるためスキップしました")
        if added:
            self._log(f"{added}件のファイルを追加しました")
        self._update_empty_hint()
        self._update_format_options()
        return event.action

    def _add_files(self):
        paths = filedialog.askopenfilenames(title="変換するファイルを選択", filetypes=self.dialog_filetypes)
        category = self._current_category()
        skipped_category = 0
        for p in paths:
            path = Path(p)
            file_category = self._category_of(path)
            if category is not None and file_category != category:
                skipped_category += 1
                continue
            if path not in self.files:
                self.files.append(path)
                self.file_listbox.insert(tk.END, path.name)
                category = file_category
        if skipped_category:
            self._log(f"{skipped_category}件は追加済みのファイルと種類（音声/動画/画像）が異なるためスキップしました")
        self._update_empty_hint()
        self._update_format_options()

    def _remove_selected(self):
        for index in reversed(self.file_listbox.curselection()):
            self.file_listbox.delete(index)
            del self.files[index]
        self._update_empty_hint()
        self._update_format_options()

    def _clear_files(self):
        self.file_listbox.delete(0, tk.END)
        self.files.clear()
        self._update_empty_hint()
        self._update_format_options()

    def _update_empty_hint(self):
        if self.files:
            self._empty_hint.place_forget()
        else:
            self._empty_hint.place(relx=0.5, rely=0.5, anchor="center")

    def _choose_output_dir(self):
        directory = filedialog.askdirectory(title="出力先フォルダを選択", initialdir=self.output_dir.get())
        if directory:
            self.output_dir.set(directory)

    def _log(self, message: str):
        self.event_queue.put({"type": "log", "message": message})

    def _poll_queue(self):
        while not self.event_queue.empty():
            event = self.event_queue.get_nowait()
            if event["type"] == "log":
                self.log_text.config(state="normal")
                self.log_text.insert(tk.END, event["message"] + "\n")
                self.log_text.see(tk.END)
                self.log_text.config(state="disabled")
            elif event["type"] == "status":
                self.status_var.set(event["message"])
            elif event["type"] == "finished":
                self.convert_button.config(state="normal")
                names = event["success_names"]
                if names:
                    files_text = "、".join(names)
                else:
                    files_text = "変換に成功したファイルはありませんでした"
                notify(
                    "変換完了",
                    f"{files_text}\n（成功 {event['success_count']} / {event['total']} 件）",
                    error=not names,
                    folder=self.output_dir.get(),
                )
        self.after(100, self._poll_queue)

    def _start_conversion(self):
        if not self.files:
            notify("ファイル未選択", "変換するファイルを追加してください。", error=True)
            return
        if not self.output_dir.get():
            notify("出力先未選択", "出力先フォルダを選択してください。", error=True)
            return

        Path(self.output_dir.get()).mkdir(parents=True, exist_ok=True)

        self.convert_button.config(state="disabled")
        thread = threading.Thread(target=self._run_conversion, daemon=True)
        thread.start()

    def _run_conversion(self):
        output_dir = Path(self.output_dir.get())
        output_format = self.format_var.get()
        category = self._current_category()
        sample_rate = self.sample_rate_var.get()
        bitrate = self.bitrate_var.get()
        bit_depth = self.bit_depth_var.get() if str(self.bit_depth_combo["state"]) != "disabled" else None
        quality = int(self.quality_var.get()) if str(self.quality_combo["state"]) != "disabled" else None

        total = len(self.files)
        success_count = 0
        success_names: list[str] = []

        for index, file_path in enumerate(self.files, start=1):
            self.event_queue.put({"type": "status", "message": f"変換中 ({index}/{total}): {file_path.name}"})
            self._log(f"変換中: {file_path.name}")

            try:
                if category == "image":
                    output_path = convert_image(file_path, output_dir, output_format, quality)
                elif category == "video" and output_format == GIF_FORMAT:
                    output_path = convert_to_gif(file_path, output_dir)
                elif category == "video" and output_format in VIDEO_OUTPUT_FORMATS:
                    output_path = convert_video(file_path, output_dir, output_format)
                else:
                    output_path = convert_file(file_path, output_dir, output_format, sample_rate, bitrate, bit_depth)
                self._log(f"  ✓ 完了 -> {output_path.name}")
                success_count += 1
                success_names.append(output_path.name)
            except (ConversionError, ImageConversionError) as e:
                self._log(f"  ✗ エラー: {file_path.name}\n{e}")

        self.event_queue.put({"type": "status", "message": f"完了: {success_count}/{total} 件成功"})
        self.event_queue.put({
            "type": "finished", "success_count": success_count, "total": total, "success_names": success_names,
        })


class ResizePanel(ttk.Frame):
    """画像の拡大・縮小を行うタブ"""

    def __init__(self, parent, colors):
        super().__init__(parent, padding=15)
        self.colors = colors

        self.files: list[Path] = []
        self.output_dir = tk.StringVar(value=str(DEFAULT_OUTPUT_DIR))
        self.event_queue: "queue.Queue[dict]" = queue.Queue()

        self._build_widgets()
        self.after(100, self._poll_queue)

    def _build_widgets(self):
        file_frame = ttk.LabelFrame(self, text="  📁  リサイズする画像（ドラッグ&ドロップ対応）", style="primary.TLabelframe", padding=10)
        file_frame.pack(fill="x", pady=(0, 12))

        content_row = ttk.Frame(file_frame)
        content_row.pack(fill="both", expand=True)

        self._drop_zone_border = self.colors.border
        self._drop_zone_highlight = self.colors.primary
        self._drop_zone = tk.Frame(content_row, bg=self._drop_zone_border, padx=2, pady=2)
        self._drop_zone.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._drop_zone.drop_target_register(DND_FILES)
        self._drop_zone.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self._drop_zone.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        self._drop_zone.dnd_bind("<<Drop>>", self._on_drop)

        self.file_listbox = tk.Listbox(
            self._drop_zone, height=5, selectmode=tk.EXTENDED, activestyle="none",
            bg=self.colors.inputbg, fg=self.colors.inputfg,
            selectbackground=self.colors.primary, selectforeground=self.colors.selectfg,
            highlightthickness=0, borderwidth=0,
        )
        self.file_listbox.pack(fill="both", expand=True)
        self.file_listbox.drop_target_register(DND_FILES)
        self.file_listbox.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self.file_listbox.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        self.file_listbox.dnd_bind("<<Drop>>", self._on_drop)

        self._empty_hint = ttk.Label(
            self.file_listbox, text="⬇  ここに画像をドロップ\nまたは右のボタンから選択",
            style="secondary.TLabel", font=(FONT_FAMILY, 10), justify="center",
        )
        self._update_empty_hint()

        button_col = ttk.Frame(content_row)
        button_col.pack(side="left", fill="y")
        ttk.Button(button_col, text="画像を選択", style="primary.Outline.TButton", command=self._add_files).pack(fill="x", pady=2)
        ttk.Button(button_col, text="選択を削除", style="secondary.Outline.TButton", command=self._remove_selected).pack(fill="x", pady=2)
        ttk.Button(button_col, text="すべてクリア", style="danger.Outline.TButton", command=self._clear_files).pack(fill="x", pady=2)

        self.settings_frame = ttk.LabelFrame(self, text="  ⚙  リサイズ設定", style="primary.TLabelframe", padding=8)
        settings_frame = self.settings_frame
        settings_frame.columnconfigure(1, weight=1)
        settings_frame.columnconfigure(3, weight=1)

        ttk.Label(settings_frame, text="出力フォーマット").grid(row=0, column=0, sticky="nw", padx=5, pady=3)
        self.format_var = tk.StringVar(value=IMAGE_OUTPUT_FORMATS[0])
        format_buttons_frame = ttk.Frame(settings_frame)
        format_buttons_frame.grid(row=0, column=1, columnspan=3, sticky="w", padx=5, pady=3)
        for i, fmt in enumerate(IMAGE_OUTPUT_FORMATS):
            row, col = divmod(i, 6)
            tb.Radiobutton(
                format_buttons_frame, text=fmt, variable=self.format_var, value=fmt,
                bootstyle="primary-toolbutton", command=self._on_format_change,
            ).grid(row=row, column=col, padx=(0, 4), pady=2, sticky="w")

        ttk.Label(settings_frame, text="方法").grid(row=1, column=0, sticky="w", padx=5, pady=3)
        self.mode_var = tk.StringVar(value="percent")
        mode_frame = ttk.Frame(settings_frame)
        mode_frame.grid(row=1, column=1, columnspan=3, sticky="w", padx=5, pady=3)
        tb.Radiobutton(
            mode_frame, text="倍率指定", variable=self.mode_var, value="percent",
            bootstyle="primary-toolbutton", command=self._on_mode_change,
        ).pack(side="left", padx=(0, 4))
        tb.Radiobutton(
            mode_frame, text="サイズ指定", variable=self.mode_var, value="size",
            bootstyle="primary-toolbutton", command=self._on_mode_change,
        ).pack(side="left")

        self.percent_label = ttk.Label(settings_frame, text="倍率（%）")
        self.percent_label.grid(row=2, column=0, sticky="w", padx=5, pady=3)
        self.percent_var = tk.StringVar(value="50")
        self.percent_combo = ttk.Combobox(
            settings_frame, textvariable=self.percent_var,
            values=["10", "25", "50", "75", "150", "200", "300"], width=12,
        )
        self.percent_combo.grid(row=2, column=1, sticky="w", padx=5, pady=3)

        self.width_label = ttk.Label(settings_frame, text="幅（px）")
        self.width_label.grid(row=2, column=0, sticky="w", padx=5, pady=3)
        self.width_var = tk.StringVar(value="800")
        self.width_entry = ttk.Entry(settings_frame, textvariable=self.width_var, width=14)
        self.width_entry.grid(row=2, column=1, sticky="w", padx=5, pady=3)

        self.height_label = ttk.Label(settings_frame, text="高さ（px）")
        self.height_label.grid(row=2, column=2, sticky="w", padx=5, pady=3)
        self.height_var = tk.StringVar(value="600")
        self.height_entry = ttk.Entry(settings_frame, textvariable=self.height_var, width=14)
        self.height_entry.grid(row=2, column=3, sticky="w", padx=5, pady=3)

        self.keep_aspect_var = tk.BooleanVar(value=True)
        self.keep_aspect_check = ttk.Checkbutton(
            settings_frame, text="アスペクト比を維持（高さは自動計算）",
            variable=self.keep_aspect_var, command=self._on_mode_change,
        )
        self.keep_aspect_check.grid(row=3, column=0, columnspan=4, sticky="w", padx=5, pady=3)

        self.quality_label = ttk.Label(settings_frame, text="画質")
        self.quality_label.grid(row=4, column=0, sticky="w", padx=5, pady=3)
        self.quality_var = tk.StringVar(value="90")
        self.quality_combo = ttk.Combobox(
            settings_frame, textvariable=self.quality_var,
            values=["100", "95", "90", "85", "80", "70", "60"],
            state="disabled", width=12,
        )
        self.quality_combo.grid(row=4, column=1, sticky="w", padx=5, pady=3)

        self._percent_widgets = [self.percent_label, self.percent_combo]
        self._size_widgets = [self.width_label, self.width_entry, self.height_label, self.height_entry, self.keep_aspect_check]
        self._quality_widgets = [self.quality_label, self.quality_combo]

        ttk.Label(settings_frame, text="出力先フォルダ").grid(row=5, column=0, sticky="w", padx=5, pady=3)
        ttk.Entry(settings_frame, textvariable=self.output_dir).grid(
            row=5, column=1, columnspan=2, sticky="ew", padx=5, pady=3
        )
        ttk.Button(settings_frame, text="参照", style="secondary.Outline.TButton", command=self._choose_output_dir).grid(
            row=5, column=3, sticky="w", padx=5, pady=3
        )

        self._on_mode_change()
        self._on_format_change()

        self.resize_button = ttk.Button(
            self, text="▶  リサイズ開始", style="primary.TButton", command=self._start_resize,
        )
        self.resize_button.pack(fill="x", ipady=6, pady=(0, 10))
        self._update_settings_visibility()

        self.status_var = tk.StringVar(value="待機中")
        ttk.Label(self, textvariable=self.status_var, style="secondary.TLabel").pack(anchor="w", pady=(0, 6))

        log_frame = ttk.LabelFrame(self, text="  📝  ログ", style="secondary.TLabelframe", padding=8)
        log_frame.pack(fill="both", expand=True)

        log_scrollbar = ttk.Scrollbar(log_frame)
        log_scrollbar.pack(side="right", fill="y")

        self.log_text = tk.Text(
            log_frame, height=10, state="disabled", relief="flat", borderwidth=0,
            bg=self.colors.inputbg, fg=self.colors.fg, insertbackground=self.colors.fg,
            font=(FONT_FAMILY, 10), yscrollcommand=log_scrollbar.set,
        )
        self.log_text.pack(fill="both", expand=True)
        log_scrollbar.config(command=self.log_text.yview)

    def _on_mode_change(self):
        is_percent = self.mode_var.get() == "percent"
        self._set_widgets_visible(self._percent_widgets, is_percent)
        self._set_widgets_visible(self._size_widgets, not is_percent)
        if not is_percent:
            self.height_entry.config(state="disabled" if self.keep_aspect_var.get() else "normal")

    def _on_format_change(self):
        output_format = self.format_var.get()
        is_quality_target = output_format in QUALITY_FORMATS
        self._set_widgets_visible(self._quality_widgets, is_quality_target)
        self.quality_combo.config(state="readonly" if is_quality_target else "disabled")

    def _set_widgets_visible(self, widgets, visible):
        for widget in widgets:
            if visible:
                widget.grid()
            else:
                widget.grid_remove()

    def _update_settings_visibility(self):
        if self.files:
            if not self.settings_frame.winfo_ismapped():
                self.settings_frame.pack(fill="x", pady=(0, 12), before=self.resize_button)
        else:
            self.settings_frame.pack_forget()

    def _on_drag_enter(self, event):
        self._drop_zone.config(bg=self._drop_zone_highlight)
        return event.action

    def _on_drag_leave(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        return event.action

    def _on_drop(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        dropped_paths = self.tk.splitlist(event.data)
        added, skipped = 0, 0
        for raw_path in dropped_paths:
            path = Path(raw_path)
            if path.suffix.lower() not in IMAGE_EXTENSIONS:
                skipped += 1
                continue
            if path not in self.files:
                self.files.append(path)
                self.file_listbox.insert(tk.END, path.name)
                added += 1
        if skipped:
            self._log(f"{skipped}件は対応していない拡張子のためスキップしました")
        if added:
            self._log(f"{added}件の画像を追加しました")
        self._update_empty_hint()
        self._update_settings_visibility()
        return event.action

    def _add_files(self):
        paths = filedialog.askopenfilenames(
            title="リサイズする画像を選択",
            filetypes=[("画像ファイル", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff *.tif"), ("すべてのファイル", "*.*")],
        )
        for p in paths:
            path = Path(p)
            if path not in self.files:
                self.files.append(path)
                self.file_listbox.insert(tk.END, path.name)
        self._update_empty_hint()
        self._update_settings_visibility()

    def _remove_selected(self):
        for index in reversed(self.file_listbox.curselection()):
            self.file_listbox.delete(index)
            del self.files[index]
        self._update_empty_hint()
        self._update_settings_visibility()

    def _clear_files(self):
        self.file_listbox.delete(0, tk.END)
        self.files.clear()
        self._update_empty_hint()
        self._update_settings_visibility()

    def _update_empty_hint(self):
        if self.files:
            self._empty_hint.place_forget()
        else:
            self._empty_hint.place(relx=0.5, rely=0.5, anchor="center")

    def _choose_output_dir(self):
        directory = filedialog.askdirectory(title="出力先フォルダを選択", initialdir=self.output_dir.get())
        if directory:
            self.output_dir.set(directory)

    def _log(self, message: str):
        self.event_queue.put({"type": "log", "message": message})

    def _poll_queue(self):
        while not self.event_queue.empty():
            event = self.event_queue.get_nowait()
            if event["type"] == "log":
                self.log_text.config(state="normal")
                self.log_text.insert(tk.END, event["message"] + "\n")
                self.log_text.see(tk.END)
                self.log_text.config(state="disabled")
            elif event["type"] == "status":
                self.status_var.set(event["message"])
            elif event["type"] == "finished":
                self.resize_button.config(state="normal")
                names = event["success_names"]
                files_text = "、".join(names) if names else "リサイズに成功したファイルはありませんでした"
                notify(
                    "リサイズ完了",
                    f"{files_text}\n（成功 {event['success_count']} / {event['total']} 件）",
                    error=not names,
                    folder=self.output_dir.get(),
                )
        self.after(100, self._poll_queue)

    def _start_resize(self):
        if not self.files:
            notify("ファイル未選択", "リサイズする画像を追加してください。", error=True)
            return
        if not self.output_dir.get():
            notify("出力先未選択", "出力先フォルダを選択してください。", error=True)
            return

        if self.mode_var.get() == "percent":
            try:
                percent = float(self.percent_var.get())
                if percent <= 0:
                    raise ValueError
            except ValueError:
                notify("入力エラー", "倍率には正の数値を入力してください。", error=True)
                return
        else:
            try:
                width = int(self.width_var.get())
                if width <= 0:
                    raise ValueError
                if not self.keep_aspect_var.get():
                    height = int(self.height_var.get())
                    if height <= 0:
                        raise ValueError
            except ValueError:
                notify("入力エラー", "幅・高さには正の整数を入力してください。", error=True)
                return

        Path(self.output_dir.get()).mkdir(parents=True, exist_ok=True)

        self.resize_button.config(state="disabled")
        thread = threading.Thread(target=self._run_resize, daemon=True)
        thread.start()

    def _run_resize(self):
        output_dir = Path(self.output_dir.get())
        is_percent = self.mode_var.get() == "percent"
        percent = float(self.percent_var.get()) if is_percent else None
        keep_aspect = self.keep_aspect_var.get()
        width = int(self.width_var.get()) if not is_percent else None
        height = int(self.height_var.get()) if not is_percent and not keep_aspect else None
        output_format = self.format_var.get()
        quality = int(self.quality_var.get()) if str(self.quality_combo["state"]) != "disabled" else None

        total = len(self.files)
        success_count = 0
        success_names: list[str] = []

        for index, file_path in enumerate(self.files, start=1):
            self.event_queue.put({"type": "status", "message": f"リサイズ中 ({index}/{total}): {file_path.name}"})
            self._log(f"リサイズ中: {file_path.name}")

            try:
                if is_percent:
                    output_path = resize_by_percent(file_path, output_dir, percent, output_format, quality)
                else:
                    output_path = resize_to_size(file_path, output_dir, width, height, keep_aspect, output_format, quality)
                self._log(f"  ✓ 完了 -> {output_path.name}")
                success_count += 1
                success_names.append(output_path.name)
            except ResizeError as e:
                self._log(f"  ✗ エラー: {file_path.name}\n{e}")

        self.event_queue.put({"type": "status", "message": f"完了: {success_count}/{total} 件成功"})
        self.event_queue.put({
            "type": "finished", "success_count": success_count, "total": total, "success_names": success_names,
        })


class QrTab(ttk.Frame):
    """URL/テキストからQRコードを生成するタブ"""

    def __init__(self, parent, colors):
        super().__init__(parent, padding=15)
        self.colors = colors
        self.qr_image = None
        self.qr_photo = None
        self.size_labels = {qr_size_label(name, box): box for name, box in QR_SIZE_STEPS}
        self._build_widgets()

    def _build_widgets(self):
        input_frame = ttk.LabelFrame(self, text="  🔗  URL / テキスト", style="primary.TLabelframe", padding=10)
        input_frame.pack(fill="x", pady=(0, 12))

        self.text_var = tk.StringVar()
        entry = ttk.Entry(input_frame, textvariable=self.text_var)
        entry.pack(fill="x", side="left", expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self._generate())

        ttk.Label(input_frame, text="サイズ").pack(side="left", padx=(0, 4))
        self.size_var = tk.StringVar(value=list(self.size_labels)[1])
        ttk.Combobox(
            input_frame, textvariable=self.size_var, values=list(self.size_labels),
            state="readonly", width=14,
        ).pack(side="left")

        self.generate_button = ttk.Button(
            self, text="▶  QRコード生成", style="primary.TButton", command=self._generate,
        )
        self.generate_button.pack(fill="x", ipady=6, pady=(0, 10))

        preview_frame = ttk.LabelFrame(self, text="  🖼  プレビュー", style="secondary.TLabelframe", padding=10)
        preview_frame.pack(fill="both", expand=True, pady=(0, 10))

        self.preview_label = ttk.Label(preview_frame, anchor="center", style="secondary.TLabel", text="ここにQRコードが表示されます")
        self.preview_label.pack(fill="both", expand=True)

        save_frame = ttk.Frame(self)
        save_frame.pack(fill="x")

        ttk.Label(save_frame, text="形式").pack(side="left", padx=(0, 4))
        self.format_var = tk.StringVar(value="PNG")
        ttk.Combobox(
            save_frame, textvariable=self.format_var, values=list(SAVE_FORMATS),
            state="readonly", width=6,
        ).pack(side="left", padx=(0, 8))

        self.save_button = ttk.Button(
            save_frame, text="💾  画像を保存", style="secondary.Outline.TButton", command=self._save, state="disabled",
        )
        self.save_button.pack(side="left", fill="x", expand=True)

        self.status_var = tk.StringVar(value="待機中")
        ttk.Label(self, textvariable=self.status_var, style="secondary.TLabel").pack(anchor="w", pady=(8, 0))

    def _generate(self):
        text = self.text_var.get().strip()
        if not text:
            notify("入力なし", "QRコードにするURLかテキストを入力してください。", error=True)
            return

        box_size = self.size_labels[self.size_var.get()]
        try:
            self.qr_image = generate_qr_image(text, box_size=box_size)
        except Exception as e:
            notify("生成エラー", f"QRコードの生成に失敗しました。\n{e}", error=True)
            return

        preview = self.qr_image.copy()
        preview.thumbnail((320, 320))
        self.qr_photo = ImageTk.PhotoImage(preview)
        self.preview_label.config(image=self.qr_photo, text="")
        self.save_button.config(state="normal")
        width, height = self.qr_image.size
        self.status_var.set(f"生成しました（{width}×{height}px）")

    def _save(self):
        if self.qr_image is None:
            return
        extension, pil_format = SAVE_FORMATS[self.format_var.get()]
        path = filedialog.asksaveasfilename(
            title="QRコード画像を保存",
            initialdir=str(DEFAULT_OUTPUT_DIR),
            initialfile=f"qrcode{extension}",
            defaultextension=extension,
            filetypes=[(f"{self.format_var.get()}画像", f"*{extension}")],
        )
        if not path:
            return
        try:
            save_qr_image(self.qr_image, Path(path), pil_format)
        except Exception as e:
            notify("保存エラー", f"画像の保存に失敗しました。\n{e}", error=True)
            return
        self.status_var.set(f"保存しました: {Path(path).name}")


class QrDecodeTab(ttk.Frame):
    """QRコードの画像を読み取るタブ"""

    def __init__(self, parent, colors, on_open_shorten=None):
        super().__init__(parent, padding=15)
        self.colors = colors
        self.on_open_shorten = on_open_shorten
        self.preview_photo = None
        self._results: list[str] = []
        self._build_widgets()

    def _build_widgets(self):
        file_frame = ttk.LabelFrame(
            self, text="  📁  QRコードの画像（ドラッグ&ドロップ対応）", style="primary.TLabelframe", padding=10,
        )
        file_frame.pack(fill="x", pady=(0, 12))

        self._drop_zone_border = self.colors.border
        self._drop_zone_highlight = self.colors.primary
        self._drop_zone = tk.Frame(file_frame, bg=self._drop_zone_border, padx=2, pady=2, height=180)
        self._drop_zone.pack(fill="x")
        self._drop_zone.pack_propagate(False)
        self._drop_zone.drop_target_register(DND_FILES)
        self._drop_zone.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self._drop_zone.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        self._drop_zone.dnd_bind("<<Drop>>", self._on_drop)

        self.preview_label = ttk.Label(
            self._drop_zone, anchor="center", style="secondary.TLabel",
            text="⬇  ここに画像をドロップ\nまたは下のボタンから選択・貼り付け",
        )
        self.preview_label.pack(fill="both", expand=True)

        button_row = ttk.Frame(self)
        button_row.pack(fill="x", pady=(0, 12))
        ttk.Button(
            button_row, text="画像を選択", style="primary.Outline.TButton", command=self._select_file,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(
            button_row, text="📋  クリップボードから貼り付け", style="primary.Outline.TButton",
            command=self._paste_from_clipboard,
        ).pack(side="left", fill="x", expand=True)

        result_frame = ttk.LabelFrame(self, text="  ✅  読み取り結果", style="secondary.TLabelframe", padding=10)
        result_frame.pack(fill="both", expand=True, pady=(0, 10))

        self.result_text = tk.Text(
            result_frame, height=5, state="disabled", relief="flat", borderwidth=0,
            bg=self.colors.inputbg, fg=self.colors.fg, insertbackground=self.colors.fg,
            font=(FONT_FAMILY, 10), wrap="word",
        )
        self.result_text.pack(fill="both", expand=True)

        action_row = ttk.Frame(self)
        action_row.pack(fill="x")
        ttk.Button(
            action_row, text="📋  コピー", style="secondary.Outline.TButton", command=self._copy,
        ).pack(side="left", padx=(0, 4))
        self.open_button = ttk.Button(
            action_row, text="🌐  ブラウザで開く", style="secondary.Outline.TButton",
            command=self._open_in_browser, state="disabled",
        )
        self.open_button.pack(side="left", padx=(0, 4))
        self.shorten_button = ttk.Button(
            action_row, text="✂️  URL短縮へ", style="secondary.Outline.TButton",
            command=self._send_to_shorten, state="disabled",
        )
        self.shorten_button.pack(side="left")

        self.status_var = tk.StringVar(value="待機中")
        ttk.Label(self, textvariable=self.status_var, style="secondary.TLabel").pack(anchor="w", pady=(8, 0))

    def _on_drag_enter(self, event):
        self._drop_zone.config(bg=self._drop_zone_highlight)
        return event.action

    def _on_drag_leave(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        return event.action

    def _on_drop(self, event):
        self._drop_zone.config(bg=self._drop_zone_border)
        paths = self.tk.splitlist(event.data)
        if paths:
            self._load_path(Path(paths[0]))
        return event.action

    def _select_file(self):
        path = filedialog.askopenfilename(
            title="QRコードの画像を選択",
            filetypes=[
                ("画像ファイル", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff *.tif"),
                ("すべてのファイル", "*.*"),
            ],
        )
        if path:
            self._load_path(Path(path))

    def _load_path(self, path: Path):
        try:
            image = Image.open(path)
            self._process_image(image)
        except Exception as e:
            notify("読み込みエラー", f"画像を開けませんでした。\n{e}", error=True)

    def _paste_from_clipboard(self):
        image = ImageGrab.grabclipboard()
        if not isinstance(image, Image.Image):
            notify("画像なし", "クリップボードに画像が見つかりませんでした。", error=True)
            return
        self._process_image(image)

    def _process_image(self, image: Image.Image):
        preview = image.copy()
        preview.thumbnail((320, 170))
        self.preview_photo = ImageTk.PhotoImage(preview)
        self.preview_label.config(image=self.preview_photo, text="")

        self._results = decode_qr_image(image)
        self._show_results()

    def _show_results(self):
        self.result_text.config(state="normal")
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert(tk.END, "\n".join(self._results))
        self.result_text.config(state="disabled")

        if not self._results:
            self.status_var.set("QRコードが見つかりませんでした")
            self.open_button.config(state="disabled")
            self.shorten_button.config(state="disabled")
            return

        self.status_var.set(f"{len(self._results)}件のコードを読み取りました")
        is_single_url = len(self._results) == 1 and looks_like_url(self._results[0])
        self.open_button.config(state="normal" if is_single_url else "disabled")
        self.shorten_button.config(state="normal" if (is_single_url and self.on_open_shorten) else "disabled")

    def _copy(self):
        if not self._results:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(self._results))
        self.status_var.set("クリップボードにコピーしました")

    def _open_in_browser(self):
        if len(self._results) == 1:
            webbrowser.open(normalize_url(self._results[0]))

    def _send_to_shorten(self):
        if len(self._results) == 1 and self.on_open_shorten:
            self.on_open_shorten(self._results[0])


class ShortenTab(ttk.Frame):
    """URLを短縮するタブ"""

    def __init__(self, parent, colors, on_create_qr=None):
        super().__init__(parent, padding=15)
        self.colors = colors
        self.on_create_qr = on_create_qr
        self.event_queue: "queue.Queue[dict]" = queue.Queue()
        self._build_widgets()
        self.after(100, self._poll_queue)

    def _build_widgets(self):
        input_frame = ttk.LabelFrame(self, text="  🔗  短縮するURL", style="primary.TLabelframe", padding=10)
        input_frame.pack(fill="x", pady=(0, 12))

        self.url_var = tk.StringVar()
        entry = ttk.Entry(input_frame, textvariable=self.url_var)
        entry.pack(fill="x")
        entry.bind("<Return>", lambda _e: self._start_shorten())

        self.shorten_button = ttk.Button(
            self, text="▶  短縮する", style="primary.TButton", command=self._start_shorten,
        )
        self.shorten_button.pack(fill="x", ipady=6, pady=(0, 12))

        result_frame = ttk.LabelFrame(self, text="  ✅  結果", style="secondary.TLabelframe", padding=10)
        result_frame.pack(fill="x", pady=(0, 10))

        self.result_var = tk.StringVar()
        result_entry = ttk.Entry(result_frame, textvariable=self.result_var, state="readonly")
        result_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ttk.Button(result_frame, text="📋  コピー", style="secondary.Outline.TButton", command=self._copy).pack(side="left", padx=(0, 4))

        self.qr_button = ttk.Button(
            result_frame, text="📷  QR化", style="secondary.Outline.TButton", command=self._create_qr, state="disabled",
        )
        self.qr_button.pack(side="left")

        self.status_var = tk.StringVar(value="待機中")
        ttk.Label(self, textvariable=self.status_var, style="secondary.TLabel").pack(anchor="w")

    def _start_shorten(self):
        raw_url = self.url_var.get().strip()
        if not raw_url:
            notify("入力なし", "短縮するURLを入力してください。", error=True)
            return

        url = normalize_url(raw_url)
        self.shorten_button.config(state="disabled")
        self.status_var.set("短縮中...")
        thread = threading.Thread(target=self._run_shorten, args=(url,), daemon=True)
        thread.start()

    def _run_shorten(self, url: str):
        try:
            short_url = shorten_url(url)
            self.event_queue.put({"type": "success", "short_url": short_url})
        except ShortenError as e:
            self.event_queue.put({"type": "error", "message": str(e)})

    def _poll_queue(self):
        while not self.event_queue.empty():
            event = self.event_queue.get_nowait()
            self.shorten_button.config(state="normal")
            if event["type"] == "success":
                self.result_var.set(event["short_url"])
                self.status_var.set("完了しました")
                self.qr_button.config(state="normal")
            elif event["type"] == "error":
                self.status_var.set("失敗しました")
                notify("短縮エラー", event["message"], error=True)
        self.after(100, self._poll_queue)

    def _copy(self):
        short_url = self.result_var.get()
        if not short_url:
            return
        self.clipboard_clear()
        self.clipboard_append(short_url)
        self.status_var.set("クリップボードにコピーしました")

    def _create_qr(self):
        short_url = self.result_var.get()
        if not short_url or self.on_create_qr is None:
            return
        self.on_create_qr(short_url)

    def autofill_from_clipboard(self):
        """タブ表示時に、入力欄が空でクリップボードがURLらしければ自動で入れる"""
        if self.url_var.get().strip():
            return
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            return
        if looks_like_url(clip):
            self.url_var.set(clip.strip())


class ToolBoxApp(TkinterDnD.Tk):
    """フォーマット変換・QRコード生成・URL短縮を1つにまとめたアプリ"""

    def __init__(self):
        super().__init__()
        self.title("ToolBox")
        self.geometry("840x820")
        self.resizable(False, False)

        # 既定フォントが日本語で見づらいため、classic tk / ttk 両方に読みやすいフォントを適用
        self.option_add("*Font", (FONT_FAMILY, 10))

        self.style = tb.Style(theme="cosmo")
        colors = self.style.colors
        self.style.configure(".", font=(FONT_FAMILY, 10))
        for widget_style in (
            "TLabel", "TButton", "TEntry", "TCombobox", "TLabelframe.Label",
            "primary.TButton", "secondary.TButton", "primary.Outline.TButton",
            "secondary.Outline.TButton", "danger.Outline.TButton",
        ):
            self.style.configure(widget_style, font=(FONT_FAMILY, 10))
        self.configure(bg=colors.bg)

        header = ttk.Frame(self, padding=(20, 16, 20, 8))
        header.pack(fill="x")
        ttk.Label(header, text="🧰 ToolBox", font=(FONT_FAMILY, 17, "bold")).pack(anchor="w")
        ttk.Label(
            header, text="フォーマット変換・画像リサイズ・QRコード生成/読み取り・URL短縮をまとめて利用",
            style="secondary.TLabel", font=(FONT_FAMILY, 10),
        ).pack(anchor="w")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=15, pady=(5, 15))

        sidebar = ttk.Frame(body, width=170, padding=(4, 4))
        sidebar.pack(side="left", fill="y", padx=(0, 12))
        sidebar.pack_propagate(False)

        content = ttk.Frame(body)
        content.pack(side="left", fill="both", expand=True)
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        pages: dict[str, ttk.Frame] = {}

        def show_page(key):
            nav_var.set(key)
            page = pages.get(key)
            if page is not None:
                page.tkraise()
                if key == "shorten":
                    shorten_tab.autofill_from_clipboard()

        filetypes = [
            (
                "音声・動画・画像ファイル",
                "*.mp3 *.wav *.flac *.aac *.ogg *.m4a *.wma *.mp4 *.mov *.avi *.mkv *.webm "
                "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff *.tif",
            ),
            ("すべてのファイル", "*.*"),
        ]
        converter_tab = ConverterPanel(
            content, colors, AUDIO_EXTENSIONS | VIDEO_EXTENSIONS | IMAGE_EXTENSIONS, filetypes
        )
        resize_tab = ResizePanel(content, colors)
        qr_tab = QrTab(content, colors)

        def create_qr_from_url(url: str):
            qr_tab.text_var.set(url)
            qr_tab._generate()
            show_page("qr_gen")

        def send_to_shorten(url: str):
            shorten_tab.url_var.set(url)
            show_page("shorten")

        qr_decode_tab = QrDecodeTab(content, colors, on_open_shorten=send_to_shorten)
        shorten_tab = ShortenTab(content, colors, on_create_qr=create_qr_from_url)

        pages.update({
            "converter": converter_tab,
            "resize": resize_tab,
            "qr_gen": qr_tab,
            "qr_decode": qr_decode_tab,
            "shorten": shorten_tab,
        })
        for page in pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        nav_items = [
            ("converter", "フォーマット変換"),
            ("resize", "画像リサイズ"),
            ("qr_gen", "QRコード生成"),
            ("qr_decode", "QR読み取り"),
            ("shorten", "URL短縮"),
        ]
        # 他所で使う"primary.Toolbutton"（フォーマット選択のセグメントボタン等）とは
        # 独立したスタイルにして、サイドバー専用にフォントサイズ・色をはっきりさせる
        self.style.configure(
            "Sidebar.Toolbutton",
            anchor="w",
            font=(FONT_FAMILY, 12, "bold"),
            padding=(14, 12),
            relief="flat",
            borderwidth=0,
            foreground=colors.fg,
            background=colors.bg,
        )
        self.style.map(
            "Sidebar.Toolbutton",
            background=[("selected", colors.primary)],
            foreground=[("selected", "#ffffff")],
        )

        nav_var = tk.StringVar(value=nav_items[0][0])
        for key, label in nav_items:
            tb.Radiobutton(
                sidebar, text=label, variable=nav_var, value=key, style="Sidebar.Toolbutton",
                command=lambda k=key: show_page(k),
            ).pack(fill="x", pady=2)

        show_page(nav_items[0][0])


if __name__ == "__main__":
    app = ToolBoxApp()
    app.mainloop()
