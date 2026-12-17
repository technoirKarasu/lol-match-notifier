"""使い方: python -m notifier [--config config.toml] [--test-notify] [--background]

--background は黒い窓なしで動かすとき用（start.bat から pyw で起動する）。
画面に出していた内容は notifier.log に書き、二重起動を防ぎ、stop.bat で止められるよう notifier.pid を書く。
"""

from __future__ import annotations

import argparse
import atexit
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config_store import ConfigError, build_notifier, load_config, reply_topic, settings_from_config
from .remote import ReplyListener
from .watcher import run


LOG_FILE = "notifier.log"
PID_FILE = "notifier.pid"
LOCK_FILE = "notifier.lock"

__all__ = ["ConfigError", "build_notifier", "load_config", "reply_topic", "SingleInstance", "write_pid", "main"]


class SingleInstance:
    """ロックファイルで二重起動を防ぐ。ロックはプロセスが終われば（強制終了でも）OSが外す。"""

    def __init__(self, path: Path):
        self.path = path
        self._file = None

    def acquire(self) -> bool:
        f = self.path.open("a+")
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._file = f
        return True

    def release(self) -> None:
        if self._file:
            self._file.close()
            self._file = None


def show_error(message: str, background: bool) -> None:
    """窓なしのときは画面に出ないので、Windows のメッセージボックスで知らせる。"""
    logging.error(message)
    if background and os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "LoL Match Notifier", 0x10)


def setup_logging(verbose: bool, log_file: Path | None) -> None:
    if log_file:
        handler: logging.Handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
        datefmt = "%m/%d %H:%M:%S"
    else:
        handler = logging.StreamHandler()
        datefmt = "%H:%M:%S"
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(message)s",
        datefmt=datefmt,
        handlers=[handler],
        force=True,
    )


def write_pid(path: Path) -> None:
    path.write_text(str(os.getpid()), encoding="ascii")

    def cleanup() -> None:
        try:
            if path.read_text(encoding="ascii").strip() == str(os.getpid()):
                path.unlink()
        except OSError:
            pass

    atexit.register(cleanup)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="lol-match-notifier")
    p.add_argument("--config", default="config.toml")
    p.add_argument("--test-notify", action="store_true", help="テスト通知を1件送って終了")
    p.add_argument("--background", action="store_true", help="窓なしで動かす（ログは notifier.log）")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    background = args.background

    setup_logging(args.verbose, Path(LOG_FILE) if background else None)
    try:
        cfg = load_config(Path(args.config))
        notifier = build_notifier(cfg)
    except (ConfigError, ValueError) as e:
        show_error(str(e), background)
        sys.exit(1)

    if args.test_notify:
        notifier.send("テスト通知", "LoL Match Notifier の設定ができています", urgent=True)
        logging.info("テスト通知を送りました。スマホに届いたか確認してください。")
        return

    if background:
        lock = SingleInstance(Path(LOCK_FILE))
        if not lock.acquire():
            show_error("LoL Match Notifier はもう動いています。止めるときは stop.bat を使ってください。", background)
            sys.exit(1)
        write_pid(Path(PID_FILE))

    settings = settings_from_config(cfg)
    wait_for_tokens = None
    topic = reply_topic(cfg)
    if topic:
        listener = ReplyListener(cfg.get("ntfy_server", "https://ntfy.sh"), topic).start()
        wait_for_tokens = listener.wait
        logging.info("スマホからの承諾: 有効")
    if background:
        logging.info("監視を始めます（窓なし。止めるときは stop.bat）")
    else:
        logging.info("監視を始めます（止めるときは Ctrl+C）")
    try:
        run(notifier, settings, wait_for_tokens=wait_for_tokens)
    except KeyboardInterrupt:
        logging.info("終了しました")


if __name__ == "__main__":
    main()
