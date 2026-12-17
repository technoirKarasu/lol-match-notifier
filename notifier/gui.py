"""設定画面つきの起動（exe / app.pyw）。

ダブルクリックすると小さな窓が開き、合言葉（トピック名）の確認・変更、監視の開始と停止、
テスト通知ができる。設定は config.toml に書き出すので、ファイルを手で開く必要はない。
ログは窓の下と notifier.log に出る。
"""

from __future__ import annotations

import argparse
import logging
import queue
import sys
import threading
import time
from logging.handlers import QueueHandler, RotatingFileHandler
from pathlib import Path

from . import autostart
from .__main__ import SingleInstance
from .config_store import (
    CONFIG_NAME,
    ConfigError,
    app_dir,
    build_notifier,
    generate_topic,
    is_valid_topic,
    load_or_default,
    save_config,
)
from .monitor import Monitor

TITLE = "LoL Match Notifier"
LOG_NAME = "notifier.log"
LOCK_NAME = "notifier.lock"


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
        root.minsize(520, 0)
        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        self.status = tk.StringVar()
        ttk.Label(frame, textvariable=self.status, font=("", 13, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")

        ttk.Label(frame, text="合言葉（トピック名）").grid(row=1, column=0, columnspan=3, sticky="w", pady=(14, 2))
        self.topic = tk.StringVar(value=str(self.cfg.get("ntfy_topic", "")))
        ttk.Entry(frame, textvariable=self.topic, font=("", 12)).grid(row=2, column=0, sticky="ew")
        ttk.Button(frame, text="コピー", command=self.copy_topic).grid(row=2, column=1, padx=(6, 0))
        ttk.Button(frame, text="作り直す", command=self.new_topic).grid(row=2, column=2, padx=(6, 0))
        ttk.Label(
            frame,
            text="スマホの「LoLマッチ承諾」アプリに、この合言葉をそのまま入れてください。\n人に見せると通知を読まれるので、自分だけのものにしてください。",
            foreground="#555",
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(2, 0))

        self.phone_accept = tk.BooleanVar(value=bool(self.cfg.get("phone_accept", True)))
        ttk.Checkbutton(frame, text="スマホから承諾する（押したときだけ。自動では承諾しません）", variable=self.phone_accept).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(12, 0)
        )

        ttk.Label(frame, text="LoL を C:\\Riot Games 以外に入れた場合だけ、そのフォルダを選ぶ").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(12, 2)
        )
        self.lockfile = tk.StringVar(value=str(self.cfg.get("lockfile_path", "")))
        ttk.Entry(frame, textvariable=self.lockfile).grid(row=6, column=0, sticky="ew")
        ttk.Button(frame, text="選ぶ…", command=self.pick_folder).grid(row=6, column=1, padx=(6, 0))
        ttk.Button(frame, text="空にする", command=lambda: self.lockfile.set("")).grid(row=6, column=2, padx=(6, 0))

        self.autostart = tk.BooleanVar(value=autostart.is_enabled())
        auto = ttk.Checkbutton(frame, text="Windows の起動時に自動で起動する（最小化して監視）", variable=self.autostart, command=self.toggle_autostart)
        auto.grid(row=7, column=0, columnspan=3, sticky="w", pady=(12, 0))
        if not autostart.supported():
            auto.state(["disabled"])

        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, columnspan=3, sticky="w", pady=(16, 0))
        ttk.Button(buttons, text="保存して開始", command=self.save_and_start).pack(side="left")
        ttk.Button(buttons, text="止める", command=self.stop).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="テスト通知", command=self.test_notify).pack(side="left", padx=(8, 0))

        ttk.Label(frame, text="ログ（この窓を閉じると監視も止まります。使わないときは最小化してください）", foreground="#555").grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(16, 2)
        )
        self.log_text = tk.Text(frame, height=8, width=70, state="disabled", wrap="word")
        self.log_text.grid(row=10, column=0, columnspan=3, sticky="nsew")
        frame.rowconfigure(10, weight=1)

        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.update_status()
        root.after(200, self.drain_log)

    # --- 画面の操作 ---

    def form_config(self) -> dict:
        cfg = dict(self.cfg)
        cfg["method"] = "ntfy"
        cfg["ntfy_topic"] = self.topic.get().strip()
        cfg["phone_accept"] = bool(self.phone_accept.get())
        cfg["lockfile_path"] = self.lockfile.get().strip()
        return cfg

    def validate(self, cfg: dict) -> bool:
        if not is_valid_topic(cfg["ntfy_topic"]):
            self._error("合言葉は英数字と - _ だけで、64文字までにしてください。")
            return False
        return True

    def save_and_start(self) -> None:
        cfg = self.form_config()
        if not self.validate(cfg):
            return
        try:
            save_config(self.config_path, cfg)
            self.cfg = cfg
            self.saved = True
            self.monitor.start(cfg)
        except (ConfigError, OSError, ValueError) as e:
            self._error(f"開始できませんでした: {e}")
        self.update_status()

    def start_if_saved(self) -> None:
        if self.saved:
            self.save_and_start()

    def stop(self) -> None:
        self.monitor.stop()
        self.update_status()

    def test_notify(self) -> None:
        cfg = self.form_config()
        if not self.validate(cfg):
            return

        def work() -> None:
            try:
                build_notifier(cfg).send("テスト通知", "LoL Match Notifier の設定ができています", urgent=True)
                logging.info("テスト通知を送りました。スマホに届いたか確認してください。")
            except Exception as e:
                logging.error("テスト通知を送れませんでした: %s", e)

        threading.Thread(target=work, daemon=True).start()

    def copy_topic(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.topic.get().strip())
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

    def toggle_autostart(self) -> None:
        try:
            autostart.set_enabled(bool(self.autostart.get()))
            logging.info("Windows 起動時の自動起動を%sにしました", "オン" if self.autostart.get() else "オフ")
        except OSError as e:
            self.autostart.set(autostart.is_enabled())
            self._error(f"自動起動の設定を変えられませんでした: {e}")

    def update_status(self) -> None:
        if self.monitor.running:
            self.status.set("● 監視中（LoL を起動すると自動でつながります）")
        elif not self.saved:
            self.status.set("合言葉を確認して「保存して開始」を押してください")
        else:
            self.status.set("○ 止まっています")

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
        messagebox.showinfo(TITLE, "LoL Match Notifier はもう動いています。タスクバーの窓を開いてください。")
        root.destroy()
        return 1

    root = tk.Tk()
    log_queue: "queue.Queue" = queue.Queue()
    handlers: list[logging.Handler] = [_TimeQueueHandler(log_queue)]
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
        app.start_if_saved()
        if args.minimized:
            root.iconify()
    root.mainloop()
    lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
