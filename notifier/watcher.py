"""クライアントの状態の変化を見て、通知するかを決める。"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable

from .lcu import ClientNotRunning, LcuClient, find_lockfile, parse_lockfile
from .notify import Notifier

log = logging.getLogger(__name__)


@dataclass
class Settings:
    poll_interval: float = 1.0
    reconnect_interval: float = 5.0
    notify_champ_select: bool = False
    lockfile_path: str | None = None


@dataclass
class PhaseTracker:
    """前回のフェーズを覚えておき、変化したときだけイベントを返す。

    同じ ReadyCheck が続いても通知は1回だけ。キューに戻って次の
    ReadyCheck が来たら、また1回通知する。
    """

    notify_champ_select: bool = False
    last: str | None = None

    def update(self, phase: str) -> list[tuple[str, str, bool]]:
        """(タイトル, 本文, 緊急か) のリストを返す。"""
        prev, self.last = self.last, phase
        if phase == prev:
            return []
        events = []
        if phase == "ReadyCheck":
            events.append(("マッチが見つかりました", "12秒以内にLoLに戻って承諾してください", True))
        elif phase == "ChampSelect" and self.notify_champ_select:
            events.append(("チャンピオン選択が始まりました", "バンピックに参加してください", False))
        elif prev == "ReadyCheck" and phase in ("Lobby", "None"):
            # 承諾が間に合わずキューが止まった。戻ったら再度キューに入る必要がある。
            events.append(("マッチを逃しました", "キューが止まっています。戻ったら再度キューに入ってください", False))
        return events


def run(
    notifier: Notifier,
    settings: Settings,
    sleep: Callable[[float], None] = time.sleep,
    connect: Callable[[], LcuClient] | None = None,
    max_loops: int | None = None,
) -> None:
    """メインループ。クライアントの再起動にも追従する。"""

    def default_connect() -> LcuClient:
        path = find_lockfile(settings.lockfile_path)
        if path is None:
            raise ClientNotRunning("lockfile が見つかりません（クライアント未起動？）")
        return LcuClient(parse_lockfile(path.read_text(encoding="utf-8")))

    connect = connect or default_connect
    tracker = PhaseTracker(notify_champ_select=settings.notify_champ_select)
    client: LcuClient | None = None
    waiting_logged = False
    loops = 0

    while max_loops is None or loops < max_loops:
        loops += 1
        try:
            if client is None:
                client = connect()
                log.info("LoLクライアントに接続しました")
                waiting_logged = False
            phase = client.gameflow_phase()
        except ClientNotRunning as e:
            if client is not None or not waiting_logged:
                log.info("クライアント待ち: %s", e)
                waiting_logged = True
            client = None
            tracker.last = None
            sleep(settings.reconnect_interval)
            continue

        for title, message, urgent in tracker.update(phase):
            log.info("通知: %s", title)
            try:
                notifier.send(title, message, urgent)
            except Exception as e:  # 通知の失敗でループを止めない
                log.warning("通知に失敗しました: %s", e)
        sleep(settings.poll_interval)
