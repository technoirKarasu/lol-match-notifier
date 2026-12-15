"""使い方: python -m notifier [--config config.toml] [--test-notify]"""

from __future__ import annotations

import argparse
import logging
import sys
import tomllib
from pathlib import Path

from .notify import DiscordNotifier, NtfyNotifier
from .remote import ReplyListener
from .watcher import Settings, run


def load_config(path: Path) -> dict:
    if not path.exists():
        sys.exit(f"設定ファイルがありません: {path}\nconfig.example.toml をコピーして config.toml を作ってください。")
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        sys.exit(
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
    sys.exit(f"method は ntfy か discord を指定してください（今: {method}）")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="lol-match-notifier")
    p.add_argument("--config", default="config.toml")
    p.add_argument("--test-notify", action="store_true", help="テスト通知を1件送って終了")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(message)s",
        datefmt="%H:%M:%S",
    )
    cfg = load_config(Path(args.config))
    notifier = build_notifier(cfg)

    if args.test_notify:
        notifier.send("テスト通知", "LoL Match Notifier の設定ができています", urgent=True)
        print("テスト通知を送りました。スマホに届いたか確認してください。")
        return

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
        print("スマホからの承諾: 有効")
    print("監視を始めます（止めるときは Ctrl+C）")
    try:
        run(notifier, settings, wait_for_tokens=wait_for_tokens)
    except KeyboardInterrupt:
        print("終了しました")


if __name__ == "__main__":
    main()
