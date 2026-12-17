"""設定（config.toml）の読み書き。

コマンドで動かすとき（python -m notifier）と、設定画面（app.pyw / exe）のどちらからも使う。
設定画面は config.toml を自分で書き出すので、ファイルを手で開く必要がない。
"""

from __future__ import annotations

import os
import re
import secrets
import sys
import tomllib
from pathlib import Path

from .notify import DiscordNotifier, NtfyNotifier
from .watcher import Settings

APP_NAME = "LoLMatchNotifier"
CONFIG_NAME = "config.toml"

# 設定画面が書き出す項目と、その既定値（書き出す順番もこの順）
DEFAULTS: dict[str, object] = {
    "method": "ntfy",
    "ntfy_topic": "",
    "ntfy_server": "https://ntfy.sh",
    "discord_webhook_url": "",
    "phone_accept": True,
    "ntfy_reply_topic": "",
    "tap_to_accept": True,
    "poll_interval": 0.25,
    "remind_after": 5,
    "notify_champ_select": False,
    "lockfile_path": "",
}

_TOPIC = re.compile(r"^[-_A-Za-z0-9]{1,64}$")
# 読み間違えやすい文字（0/o, 1/l/i）を外した文字だけで合言葉を作る。スマホで手入力しやすいように
_TOPIC_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"


class ConfigError(Exception):
    """設定ファイルの問題。メッセージはそのまま利用者に見せる。"""


def is_frozen() -> bool:
    """exe（PyInstaller）として動いているか。"""
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """設定とログを置く場所。

    exe のときは %APPDATA%\\LoLMatchNotifier（exe をどこに置いても設定が残るように）。
    Python から動かすときは今のフォルダ（これまでどおり config.toml を横に置く）。
    """
    if not is_frozen():
        return Path.cwd()
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


def is_valid_topic(topic: str) -> bool:
    return bool(_TOPIC.match(topic))


def generate_topic() -> str:
    """推測されにくい合言葉を作る（例: lol-k7qm-3xfa-p9tc、約60ビット）。"""
    groups = ["".join(secrets.choice(_TOPIC_CHARS) for _ in range(4)) for _ in range(3)]
    return "lol-" + "-".join(groups)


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


def load_or_default(path: Path) -> dict:
    """設定画面用。ファイルが無ければ既定値（合言葉は新しく作る）を返す。"""
    cfg = dict(DEFAULTS)
    if path.exists():
        cfg.update(load_config(path))
    if not cfg.get("ntfy_topic"):
        cfg["ntfy_topic"] = generate_topic()
    return cfg


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    text = str(value)
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return f'"{escaped}"'


def dump_config(cfg: dict) -> str:
    lines = [
        "# LoL Match Notifier の設定（設定画面が書き出したファイル）",
        "# ntfy_topic は合言葉なので人に見せない",
        "",
    ]
    keys = list(DEFAULTS) + [k for k in cfg if k not in DEFAULTS]
    for key in keys:
        if key in cfg:
            lines.append(f"{key} = {_toml_value(cfg[key])}")
    return "\n".join(lines) + "\n"


def save_config(path: Path, cfg: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dump_config(cfg), encoding="utf-8")
    os.replace(tmp, path)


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


def settings_from_config(cfg: dict) -> Settings:
    return Settings(
        poll_interval=float(cfg.get("poll_interval", 0.25)),
        notify_champ_select=bool(cfg.get("notify_champ_select", False)),
        remind_after=float(cfg.get("remind_after", 5.0)),
        lockfile_path=cfg.get("lockfile_path") or None,
    )
