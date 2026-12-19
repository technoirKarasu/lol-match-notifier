"""クライアントの状態の変化を見て、通知するか・承諾するかを決める。"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable

from .lcu import ClientNotRunning, LcuClient, find_lockfile, parse_lockfile
from .notify import Notifier

log = logging.getLogger(__name__)


@dataclass
class Settings:
    poll_interval: float = 0.25
    reconnect_interval: float = 5.0
    notify_champ_select: bool = False
    lockfile_path: str | None = None
    remind_after: float = 5.0  # 承諾待ちが続いたら、この秒数後にもう一度鳴らす（0で無効）


@dataclass
class Event:
    title: str
    message: str
    urgent: bool = False
    accept_token: str | None = None


@dataclass
class PhaseTracker:
    """前回のフェーズを覚えておき、変化したときだけイベントを返す。

    同じ ReadyCheck が続いても通知は1回だけ。キューに戻って次の
    ReadyCheck が来たら、また1回通知する。

    ReadyCheck のたびに使い捨ての token を作る。スマホの「承諾」ボタンは
    この token を送り返すので、前のマッチの通知を押しても今のマッチは承諾されない。
    """

    notify_champ_select: bool = False
    last: str | None = None
    token: str | None = None
    ready_since: float | None = None
    reminded: bool = False

    def update(self, phase: str) -> list[Event]:
        prev, self.last = self.last, phase
        if phase == prev:
            return []
        if phase != "ReadyCheck":
            self.token = None
            self.ready_since = None
        events = []
        if phase == "ReadyCheck":
            self.token = secrets.token_urlsafe(8)
            self.ready_since = time.monotonic()
            self.reminded = False
            events.append(Event("マッチが見つかりました", "12秒以内に承諾してください", True, self.token))
        elif phase == "ChampSelect" and self.notify_champ_select:
            events.append(Event("チャンピオン選択が始まりました", "バンピックに参加してください"))
        elif prev == "ReadyCheck" and phase in ("Lobby", "None"):
            # 承諾が間に合わずキューが止まった。戻ったら再度キューに入る必要がある。
            events.append(Event("マッチを逃しました", "キューが止まっています。戻ったら再度キューに入ってください"))
        return events

    def reminder_due(self, remind_after: float, now: float | None = None) -> bool:
        """承諾待ちのまま remind_after 秒たったか（1回だけ True）。"""
        if remind_after <= 0 or self.reminded or self.token is None or self.ready_since is None:
            return False
        now = time.monotonic() if now is None else now
        return now - self.ready_since >= remind_after

    def accepts(self, token: str) -> bool:
        """スマホから届いた token が、今の承諾待ちのものか。"""
        return self.last == "ReadyCheck" and self.token is not None and secrets.compare_digest(token, self.token)


def _send_in_background(notifier: Notifier, event: Event) -> None:
    """通知の送信（ネットワーク往復）で監視ループを止めないよう、別スレッドで送る。"""

    def work():
        try:
            notifier.send(event.title, event.message, event.urgent, event.accept_token)
        except Exception as e:
            log.warning("通知に失敗しました: %s", e)

    threading.Thread(target=work, daemon=True).start()


def run(
    notifier: Notifier,
    settings: Settings,
    sleep: Callable[[float], None] = time.sleep,
    connect: Callable[[], LcuClient] | None = None,
    max_loops: int | None = None,
    wait_for_tokens: Callable[[float], list[str]] | None = None,
    send: Callable[[Notifier, Event], None] = _send_in_background,
    stop: threading.Event | None = None,
    on_client: Callable[[bool], None] | None = None,
) -> None:
    """メインループ。クライアントの再起動にも追従する。

    wait_for_tokens: 最大 n 秒待ち、その間にスマホから届いた承諾 token を返す関数。
    これを sleep の代わりに使うので、ボタンが押されるとすぐにループが回る。
    無ければスマホ承諾は無効。
    stop: セットされるとループを抜ける（設定画面の「停止」用）。待ち時間もすぐ切り上げる。
    on_client: LoL クライアントとつながったら True、切れたら False で呼ばれる（設定画面の表示用）。
    """
    stop = stop or threading.Event()
    if sleep is time.sleep:
        sleep = stop.wait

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
    pending: list[str] = []
    received_at = time.monotonic()

    while not stop.is_set() and (max_loops is None or loops < max_loops):
        loops += 1
        try:
            if client is None:
                client = connect()
                log.info("LoLクライアントに接続しました")
                if on_client:
                    on_client(True)
                waiting_logged = False
            phase = client.gameflow_phase()

            for event in tracker.update(phase):
                log.info("通知: %s", event.title)
                send(notifier, event)

            for token in pending:
                if not tracker.accepts(token):
                    log.info("スマホから承諾が届きましたが、対象のマッチではないので無視しました")
                    continue
                state = client.ready_check()
                if state.get("state") == "InProgress" and state.get("playerResponse") == "None":
                    client.accept_ready_check()
                    tracker.token = None  # 同じボタンの二度押しを無視する
                    # 確認の通知も優先度を上げて、スマホに早く届くようにする
                    send(notifier, Event("承諾しました", "PCに戻ってバンピックに参加してください", True))
                    log.info("スマホからの操作でマッチを承諾しました（受信から %.2f 秒）",
                             time.monotonic() - received_at)
            pending = []

            if tracker.reminder_due(settings.remind_after):
                tracker.reminded = True
                if client.ready_check().get("playerResponse") == "None":
                    log.info("通知: まだ承諾していません（再通知）")
                    send(notifier, Event("まだ承諾していません", "あと数秒で締め切られます", True, tracker.token))
        except ClientNotRunning as e:
            if client is not None or not waiting_logged:
                log.info("クライアント待ち: %s", e)
                waiting_logged = True
                if on_client:
                    on_client(False)
            client = None
            tracker.last = None
            tracker.token = None
            pending = []
            sleep(settings.reconnect_interval)
            continue

        if wait_for_tokens:
            pending = wait_for_tokens(settings.poll_interval)
            received_at = time.monotonic()
        else:
            sleep(settings.poll_interval)
