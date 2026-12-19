"""設定画面つきの起動（exe / app.pyw）。

ダブルクリックすると小さな窓が開き、開いている間はずっと監視する（閉じると止まる）。
合言葉を書き換えると、その場で保存して監視をやり直す。開始・停止のボタンは無い。
スマホからの承諾はいつもオン。ふだん触らない項目（LoL のフォルダ、合言葉の作り直し、ログ）は
「詳細設定」にまとめてある。設定は config.toml に書き出すので、ファイルを手で開く必要はない。
"""

from __future__ import annotations

import argparse
import logging
import queue
import sys
import time
from logging.handlers import QueueHandler, RotatingFileHandler
from pathlib import Path

from . import autostart
from .__main__ import SingleInstance
from .config_store import (
    CONFIG_NAME,
    ConfigError,
    app_dir,
    generate_topic,
    is_valid_topic,
    load_or_default,
    save_config,
)
from .lcu import find_install_dir
from .monitor import Monitor

TITLE = "LoL Match Notifier"
LOG_NAME = "notifier.log"
LOCK_NAME = "notifier.lock"

GREEN = "#168c50"
AMBER = "#c47800"
GRAY = "#6e727a"


def _dpi_aware() -> None:
    """Windows の高解像度画面で文字がぼやけないようにする。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class App:
    def __init__(self, root, config_path: Path, monitor: Monitor | None = None, log_queue: "queue.Queue | None" = None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.root = root
        self.config_path = config_path
        self.monitor = monitor or Monitor()
        self.saved = config_path.exists()
        self.log_queue: "queue.Queue[logging.LogRecord]" = log_queue or queue.Queue()

        try:
            self.cfg = load_or_default(config_path)
        except ConfigError as e:
            self.cfg = load_or_default(Path("__missing__"))
            self.saved = False
            self._error(str(e) + "\n\n設定画面の内容で保存し直すと直ります。")

        root.title(TITLE)
        root.minsize(540, 0)
        frame = ttk.Frame(root, padding=18)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        # 今の状態（いちばん大事な1行）
        self.status = tk.StringVar()
        self.status_label = tk.Label(frame, textvariable=self.status, font=("", 13, "bold"), anchor="w")
        self.status_label.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.substatus = tk.StringVar()
        ttk.Label(frame, textvariable=self.substatus, foreground=GRAY).grid(row=1, column=0, columnspan=2, sticky="w")

        # ① 合言葉
        ttk.Label(frame, text="① この合言葉を、スマホの「LoLマッチ承諾」アプリに入れる", font=("", 10, "bold")).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(16, 4)
        )
        self.topic = tk.StringVar(value=str(self.cfg.get("ntfy_topic", "")))
        ttk.Entry(frame, textvariable=self.topic, font=("", 14)).grid(row=3, column=0, sticky="ew")
        ttk.Button(frame, text="コピー", command=self.copy_topic).grid(row=3, column=1, padx=(6, 0))
        ttk.Label(
            frame,
            text="合言葉は自動で作ってあります。好きな文字（英数字と - _）に書き換えても使えます。\n"
            "コピーして LINE の Keep メモなどでスマホに送ると楽です。人には見せないでください。",
            foreground=GRAY,
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.topic_error = tk.StringVar()
        tk.Label(frame, textvariable=self.topic_error, fg="#c82828", anchor="w").grid(row=5, column=0, columnspan=2, sticky="w")
        self.topic.trace_add("write", lambda *_: self.schedule_apply())

        # ② 自動で始める
        ttk.Label(frame, text="② PC を起動したときに自動で始める（おすすめ）", font=("", 10, "bold")).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(16, 0)
        )

        self.autostart = tk.BooleanVar(value=autostart.is_enabled())
        auto = ttk.Checkbutton(frame, text="オンにする", variable=self.autostart, command=self.toggle_autostart)
        auto.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        if not autostart.supported():
            auto.state(["disabled"])
        ttk.Label(frame, text="このウインドウを開いている間は監視しています。閉じると止まるので、ふだんは最小化してください。", foreground=GRAY).grid(
            row=8, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )

        # 詳細設定（ふだんは閉じておく）
        self.adv_button = ttk.Button(frame, text="詳細設定 ▸", command=self.toggle_advanced)
        self.adv_button.grid(row=9, column=0, sticky="w", pady=(16, 0))
        adv = ttk.Frame(frame)
        adv.columnconfigure(0, weight=1)
        self.advanced = adv
        self._adv_open = False
        self._apply_job = None

        ttk.Label(adv, text="LoL のフォルダ（ふつうは自動で見つかります）").grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 2))
        self.lockfile = tk.StringVar(value=str(self.cfg.get("lockfile_path", "")))
        ttk.Entry(adv, textvariable=self.lockfile).grid(row=2, column=0, sticky="ew")
        ttk.Button(adv, text="選ぶ…", command=self.pick_folder).grid(row=2, column=1, padx=(6, 0))
        ttk.Button(adv, text="自動に戻す", command=lambda: self.lockfile.set("")).grid(row=2, column=2, padx=(6, 0))
        self.folder_status = tk.StringVar()
        ttk.Label(adv, textvariable=self.folder_status, foreground=GRAY).grid(row=3, column=0, columnspan=3, sticky="w")
        self.lockfile.trace_add("write", lambda *_: (self.update_folder_status(), self.schedule_apply()))

        ttk.Button(adv, text="合言葉を作り直す", command=self.new_topic).grid(row=4, column=0, sticky="w", pady=(10, 0))

        ttk.Label(adv, text="ログ").grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 2))
        self.log_text = tk.Text(adv, height=7, width=70, state="disabled", wrap="word")
        self.log_text.grid(row=6, column=0, columnspan=3, sticky="nsew")

        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.update_folder_status()
        if not self.folder_found():
            self.toggle_advanced()  # LoL が見つからない人には最初から見せる
        self.update_status()
        root.after(200, self.drain_log)

    # --- 画面の操作 ---

    def form_config(self) -> dict:
        cfg = dict(self.cfg)
        cfg["method"] = "ntfy"
        cfg["ntfy_topic"] = "".join(self.topic.get().split())
        cfg["phone_accept"] = True  # スマホからの承諾はいつもオン（押したときだけ承諾し、自動では承諾しない）
        cfg["lockfile_path"] = self.lockfile.get().strip()
        return cfg

    def schedule_apply(self) -> None:
        """入力が落ち着いたら（0.8秒後に）保存して監視をやり直す。打っている途中では動かさない。"""
        if self._apply_job is not None:
            self.root.after_cancel(self._apply_job)
        self._apply_job = self.root.after(800, self.apply)

    def apply(self) -> None:
        """今の入力を保存して監視を（やり直して）始める。開いている間はずっと監視する。"""
        self._apply_job = None
        cfg = self.form_config()
        if not is_valid_topic(cfg["ntfy_topic"]):
            self.topic_error.set("合言葉は英数字と - _ だけで、64文字までにしてください。直すまで前の合言葉で監視を続けます。")
            self.update_status()
            return
        self.topic_error.set("")
        if cfg == self.cfg and self.saved and self.monitor.running:
            return  # 変わっていない
        try:
            save_config(self.config_path, cfg)
            self.cfg = cfg
            self.saved = True
            self.monitor.start(cfg)
        except (ConfigError, OSError, ValueError) as e:
            self._error(f"監視を始められませんでした: {e}")
        self.update_status()

    # 以前の名前（テストや自動起動から呼ばれる）
    save_and_start = apply
    start = apply

    def copy_topic(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append("".join(self.topic.get().split()))
        logging.info("合言葉をコピーしました")

    def new_topic(self) -> None:
        from tkinter import messagebox

        if self.saved and not messagebox.askyesno(
            TITLE, "合言葉を作り直すと、スマホのアプリにも新しい合言葉を入れ直す必要があります。作り直しますか？"
        ):
            return
        self.topic.set(generate_topic())

    def pick_folder(self) -> None:
        from tkinter import filedialog

        folder = filedialog.askdirectory(title="League of Legends のフォルダを選んでください")
        if folder:
            self.lockfile.set(str(Path(folder) / "lockfile"))

    def toggle_advanced(self) -> None:
        if self._adv_open:
            self.advanced.grid_remove()
            self._adv_open = False
            self.adv_button.configure(text="詳細設定 ▸")
        else:
            self.advanced.grid(row=10, column=0, columnspan=2, sticky="nsew")
            self._adv_open = True
            self.adv_button.configure(text="詳細設定 ▾")

    def toggle_autostart(self) -> None:
        try:
            autostart.set_enabled(bool(self.autostart.get()))
            logging.info("PC 起動時の自動起動を%sにしました", "オン" if self.autostart.get() else "オフ")
        except OSError as e:
            self.autostart.set(autostart.is_enabled())
            self._error(f"自動起動の設定を変えられませんでした: {e}")

    def folder_found(self) -> bool:
        return find_install_dir(self.lockfile.get().strip() or None) is not None

    def update_folder_status(self) -> None:
        folder = find_install_dir(self.lockfile.get().strip() or None)
        if folder is not None:
            self.folder_status.set(f"見つかりました: {folder}")
        else:
            self.folder_status.set("見つかりません。「選ぶ…」で League of Legends のフォルダを選んでください。")

    def update_status(self) -> None:
        if self.monitor.running:
            if getattr(self.monitor, "client_connected", False):
                text, sub, color = "● 監視中", "LoL とつながっています。マッチが見つかるとスマホに知らせます。", GREEN
            else:
                text, sub, color = "● 監視中（LoL の起動を待っています）", "LoL を起動すると自動でつながります。", GREEN
        else:
            text, sub, color = "○ 止まっています", "合言葉を直すと監視を始めます。", GRAY
        connected = self.monitor.running and getattr(self.monitor, "client_connected", False)
        if not connected and not self.folder_found():
            sub = "LoL のフォルダが見つかりません。詳細設定で選んでください。"
            color = AMBER if not self.monitor.running else color
        self.status.set(text)
        self.substatus.set(sub)
        self.status_label.configure(fg=color)

    def drain_log(self) -> None:
        lines = []
        while True:
            try:
                record = self.log_queue.get_nowait()
            except queue.Empty:
                break
            lines.append(f"{getattr(record, 'asctime', '')} {record.getMessage()}".strip())
        if lines:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", "\n".join(lines) + "\n")
            self.log_text.delete("1.0", "end-200l")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.update_status()
        self.root.after(300, self.drain_log)

    def quit(self) -> None:
        self.monitor.stop(timeout=1.0)
        self.root.destroy()

    def _error(self, message: str) -> None:
        from tkinter import messagebox

        logging.error(message)
        messagebox.showerror(TITLE, message)


class _TimeQueueHandler(QueueHandler):
    """窓のログ欄に時刻を付けて渡す。"""

    def prepare(self, record):
        record = super().prepare(record)
        record.asctime = time.strftime("%H:%M:%S", time.localtime(record.created))
        return record


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog=TITLE)
    p.add_argument("--config", help="設定ファイルの場所（ふだんは指定しない）")
    p.add_argument("--minimized", action="store_true", help="最小化した状態で起動する（自動起動用）")
    p.add_argument("--smoke", action="store_true", help="画面を作ってすぐ閉じる（ビルドの確認用）")
    args = p.parse_args(argv)

    base = app_dir()
    config_path = Path(args.config) if args.config else base / CONFIG_NAME

    _dpi_aware()
    import tkinter as tk
    from tkinter import messagebox

    config_path.parent.mkdir(parents=True, exist_ok=True)
    lock = SingleInstance(config_path.parent / LOCK_NAME)
    if not args.smoke and not lock.acquire():
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(TITLE, "LoL Match Notifier はもう動いています。タスクバーのウインドウを開いてください。")
        root.destroy()
        return 1

    root = tk.Tk()
    log_queue: "queue.Queue" = queue.Queue()
    queue_handler = _TimeQueueHandler(log_queue)
    queue_handler.setFormatter(logging.Formatter("%(message)s"))  # 窓のログ欄には本文だけ出す
    handlers: list[logging.Handler] = [queue_handler]
    if not args.smoke:
        log_file = config_path.parent / LOG_NAME
        file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        handlers.append(file_handler)
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)

    app = App(root, config_path, log_queue=log_queue)
    if args.smoke:
        root.after(500, app.quit)
    else:
        app.start()
        if args.minimized:
            root.iconify()
    root.mainloop()
    lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
