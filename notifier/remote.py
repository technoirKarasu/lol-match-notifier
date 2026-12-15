"""スマホからの「承諾」を受け取る。

ntfy の返信用トピックを購読し（GET {server}/{topic}/json は1行1件のJSONを
流し続けるストリーム）、届いたメッセージ本文をキューに積む。
PC側のポートを開ける必要がなく、ルーターの設定もいらない。
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import urllib.request

log = logging.getLogger(__name__)


def parse_accept(body: str) -> str | None:
    """'accept <token>' なら token を返す。それ以外は None。"""
    parts = body.strip().split()
    if len(parts) == 2 and parts[0] == "accept":
        return parts[1]
    return None


class ReplyListener:
    def __init__(self, server: str, topic: str, timeout: float = 90.0):
        self.url = f"{server.rstrip('/')}/{topic}/json"
        self.timeout = timeout  # ntfy は約45秒ごとに keepalive を送る
        self.tokens: "queue.Queue[str]" = queue.Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="reply-listener", daemon=True)

    def start(self) -> "ReplyListener":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def handle_line(self, line: str) -> None:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return
        if event.get("event") != "message":
            return
        token = parse_accept(event.get("message", ""))
        if token:
            self.tokens.put(token)

    def _loop(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                req = urllib.request.Request(self.url, headers={"User-Agent": "lol-match-notifier"})
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    log.debug("返信用トピックを購読しました")
                    backoff = 1.0
                    for raw in res:
                        if self._stop.is_set():
                            return
                        self.handle_line(raw.decode("utf-8", errors="replace"))
            except Exception as e:  # 回線の瞬断などは再接続で吸収する
                log.debug("返信用トピックの購読が切れました: %s", e)
            time.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    def wait(self, timeout: float) -> list[str]:
        """最大 timeout 秒待つ。承諾が届いたらその場で返す（ポーリング間隔を待たない）。"""
        try:
            first = self.tokens.get(timeout=timeout)
        except queue.Empty:
            return []
        return [first] + self.drain()

    def drain(self) -> list[str]:
        out = []
        while True:
            try:
                out.append(self.tokens.get_nowait())
            except queue.Empty:
                return out
