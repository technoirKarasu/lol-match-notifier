"""設定画面から監視を動かす・止めるための入れ物。

監視ループ（watcher.run）を別スレッドで回し、stop() ですぐ止められるようにする。
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

from .config_store import build_notifier, reply_topic, settings_from_config
from .remote import ReplyListener
from .watcher import run

log = logging.getLogger(__name__)


class Monitor:
    def __init__(self, runner: Callable[..., None] = run, listener_factory=ReplyListener):
        self._runner = runner
        self._listener_factory = listener_factory
        self._thread: threading.Thread | None = None
        self._stop: threading.Event | None = None
        self._listener = None
        self.client_connected = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, cfg: dict) -> None:
        """設定を読み直して監視を始める（動いていれば止めてから）。設定の誤りは例外で返す。"""
        self.stop()
        notifier = build_notifier(cfg)
        settings = settings_from_config(cfg)
        wait_for_tokens = None
        topic = reply_topic(cfg)
        if topic:
            self._listener = self._listener_factory(cfg.get("ntfy_server", "https://ntfy.sh"), topic).start()
            wait_for_tokens = self._listener.wait
        stop = threading.Event()
        self._stop = stop
        self.client_connected = False

        def on_client(connected: bool) -> None:
            self.client_connected = connected

        def work() -> None:
            log.info("監視を始めました%s", "（スマホからの承諾: 有効）" if topic else "")
            try:
                self._runner(notifier, settings, wait_for_tokens=wait_for_tokens, stop=stop, on_client=on_client)
            except Exception:
                log.exception("監視が止まりました")
            else:
                log.info("監視を止めました")

        self._thread = threading.Thread(target=work, name="monitor", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        if self._stop is not None:
            self._stop.set()
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None
        self._stop = None
        self.client_connected = False
