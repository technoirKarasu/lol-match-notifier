"""スマホへの通知（ntfy または Discord Webhook）。"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Protocol


class Notifier(Protocol):
    def send(self, title: str, message: str, urgent: bool = False, accept_token: str | None = None) -> None: ...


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
    reply_topic を渡すと、マッチ成立の通知に「承諾」ボタンが付く。ボタンを押すと
    スマホから reply_topic に「accept <token>」が投稿され、PC側がそれを受け取って承諾する。
    tap_to_accept が True なら、通知そのものをタップしても同じ投稿が行われる
    （ntfy の click で「GET /<reply_topic>/publish?message=accept <token>」をブラウザで開く）。
    """

    def __init__(
        self,
        topic: str,
        server: str = "https://ntfy.sh",
        timeout: float = 5.0,
        reply_topic: str | None = None,
        tap_to_accept: bool = True,
    ):
        if not topic:
            raise ValueError("ntfy_topic が空です")
        self.topic = topic
        self.server = server.rstrip("/")
        self.timeout = timeout
        self.reply_topic = reply_topic
        self.tap_to_accept = tap_to_accept

    def accept_click_url(self, accept_token: str) -> str:
        """通知をタップしたときに開くURL。開くだけで reply_topic に承諾が投稿される。"""
        message = urllib.parse.quote(f"accept {accept_token}")
        return f"{self.server}/{self.reply_topic}/publish?message={message}"

    def build_payload(self, title: str, message: str, urgent: bool, accept_token: str | None = None) -> dict:
        payload = {
            "topic": self.topic,
            "title": title,
            "message": message,
            "priority": 5 if urgent else 3,
            # 緊急の通知はタイトルの頭に🚨が付いて目立つ（ntfy の tags は絵文字になる）
            "tags": ["rotating_light"] if urgent else ["video_game"],
        }
        if accept_token and self.reply_topic:
            payload["actions"] = [
                {
                    "action": "http",
                    "label": "承諾",
                    "url": f"{self.server}/{self.reply_topic}",
                    "method": "POST",
                    "body": f"accept {accept_token}",
                    "clear": True,
                }
            ]
            if self.tap_to_accept:
                payload["click"] = self.accept_click_url(accept_token)
        return payload

    def send(self, title: str, message: str, urgent: bool = False, accept_token: str | None = None) -> None:
        _post_json(self.server + "/", self.build_payload(title, message, urgent, accept_token), self.timeout)


class DiscordNotifier:
    """Discord の Webhook に投稿する。スマホのDiscordアプリで通知を受け取れる。

    Webhook はボタンの押下を受け取れないので、スマホからの承諾には対応しない。
    """

    def __init__(self, webhook_url: str, timeout: float = 5.0):
        if not webhook_url:
            raise ValueError("discord_webhook_url が空です")
        self.webhook_url = webhook_url
        self.timeout = timeout

    def build_payload(self, title: str, message: str, urgent: bool) -> dict:
        return {"content": f"**{title}**\n{message}", "username": "LoL Match Notifier"}

    def send(self, title: str, message: str, urgent: bool = False, accept_token: str | None = None) -> None:
        _post_json(self.webhook_url, self.build_payload(title, message, urgent), self.timeout)
