"""スマホへの通知（ntfy または Discord Webhook）。"""

from __future__ import annotations

import json
import urllib.request
from typing import Protocol


class Notifier(Protocol):
    def send(self, title: str, message: str, urgent: bool = False) -> None: ...


def _post_json(url: str, payload: dict, timeout: float) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "lol-match-notifier"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        res.read()


class NtfyNotifier:
    """ntfy.sh に JSON で投稿する。JSONなら日本語のタイトルも文字化けしない。

    トピック名は登録不要の「合言葉」なので、推測されにくい名前にすること。
    """

    def __init__(self, topic: str, server: str = "https://ntfy.sh", timeout: float = 5.0):
        if not topic:
            raise ValueError("ntfy_topic が空です")
        self.topic = topic
        self.server = server.rstrip("/")
        self.timeout = timeout

    def build_payload(self, title: str, message: str, urgent: bool) -> dict:
        return {
            "topic": self.topic,
            "title": title,
            "message": message,
            "priority": 5 if urgent else 3,
            "tags": ["video_game"],
        }

    def send(self, title: str, message: str, urgent: bool = False) -> None:
        _post_json(self.server + "/", self.build_payload(title, message, urgent), self.timeout)


class DiscordNotifier:
    """Discord の Webhook に投稿する。スマホのDiscordアプリで通知を受け取れる。"""

    def __init__(self, webhook_url: str, timeout: float = 5.0):
        if not webhook_url:
            raise ValueError("discord_webhook_url が空です")
        self.webhook_url = webhook_url
        self.timeout = timeout

    def build_payload(self, title: str, message: str, urgent: bool) -> dict:
        return {"content": f"**{title}**\n{message}", "username": "LoL Match Notifier"}

    def send(self, title: str, message: str, urgent: bool = False) -> None:
        _post_json(self.webhook_url, self.build_payload(title, message, urgent), self.timeout)
