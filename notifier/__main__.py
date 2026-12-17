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
import tomllib
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .notify import DiscordNotifier, NtfyNotifier
from .remote import ReplyListener
from .watcher import Settings, run


LOG_FILE = "notifier.log"
PID_FILE = "notifier.pid"
LOCK_FILE = "notifier.lock"


class ConfigError(Exception):
    """設定ファイルの問題。メッセージはそのまま利用者に見せる。"""


def load_config(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"設定ファイルがありません: {path}\nconfig.example.toml をコピーして config.toml を作ってください。")
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(
            f"{path} の書き方に誤りがあります: {e}\n"
            "Windowsのパス（\\ を含む文字列）は、ダブルクォートではなくシングルクォートで囲んでください。\n"
            "例: lockfile_path = 'C:\\Riot Games\\League of Legends\\lockfile'"
        )


def reply_topic(cfg: dict) -> str | None:
    """スマホ承諾が有効なら返信用トピック名を返す（ntfy のときだけ）。"""
    if cfg.get("method", "ntfy") != "ntfy" or not cfg.get("phone_accept", False):
        return None
    return cfg.get("ntfy_reply_topic") or f"{cfg.get('ntfy_topic', '')}-reply"


def build_notifier(cfg: dict):
    method = cfg.get("method", "ntfy")
    if method == "ntfy":
        return NtfyNotifier(
            cfg.get("ntfy_topic", ""),
            cfg.get("ntfy_server", "https://ntfy.sh"),
            reply_topic=reply_topic(cfg),
            tap_to_accept=bool(cfg.get("tap_to_accept", True)),
        )
    if method == "discord":
        return DiscordNotifier(cfg.get("discord_webhook_url", ""))
    raise ConfigError(f"method は ntfy か discord を指定してください（今: {method}）")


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

    settings = Settings(
        poll_interval=float(cfg.get("poll_interval", 0.25)),
        notify_champ_select=bool(cfg.get("notify_champ_select", False)),
        remind_after=float(cfg.get("remind_after", 5.0)),
        lockfile_path=cfg.get("lockfile_path") or None,
    )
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
