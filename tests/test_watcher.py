import time
import unittest

from notifier.lcu import ClientNotRunning
from notifier.watcher import Event, PhaseTracker, Settings, run


def sync_send(notifier, event):
    try:
        notifier.send(event.title, event.message, event.urgent, event.accept_token)
    except Exception:
        pass


class PhaseTrackerTest(unittest.TestCase):
    def titles(self, tracker, phases):
        out = []
        for p in phases:
            out += [e.title for e in tracker.update(p)]
        return out

    def test_notifies_once_per_ready_check(self):
        t = PhaseTracker()
        phases = ["Lobby", "Matchmaking", "ReadyCheck", "ReadyCheck", "ReadyCheck", "ChampSelect"]
        self.assertEqual(self.titles(t, phases), ["マッチが見つかりました"])

    def test_notifies_again_after_requeue(self):
        t = PhaseTracker()
        phases = ["Matchmaking", "ReadyCheck", "Matchmaking", "ReadyCheck"]
        self.assertEqual(self.titles(t, phases), ["マッチが見つかりました"] * 2)

    def test_ready_check_is_urgent_and_has_token(self):
        (e,) = PhaseTracker().update("ReadyCheck")
        self.assertTrue(e.urgent)
        self.assertTrue(e.accept_token)

    def test_missed_match(self):
        t = PhaseTracker()
        self.assertEqual(
            self.titles(t, ["Matchmaking", "ReadyCheck", "Lobby"]),
            ["マッチが見つかりました", "マッチを逃しました"],
        )

    def test_champ_select_optional(self):
        t = PhaseTracker(notify_champ_select=True)
        self.assertEqual(
            self.titles(t, ["ReadyCheck", "ChampSelect"]),
            ["マッチが見つかりました", "チャンピオン選択が始まりました"],
        )

    def test_token_only_valid_for_current_ready_check(self):
        t = PhaseTracker()
        (first,) = t.update("ReadyCheck")
        self.assertTrue(t.accepts(first.accept_token))
        t.update("Matchmaking")
        self.assertFalse(t.accepts(first.accept_token))
        (second,) = t.update("ReadyCheck")
        self.assertNotEqual(first.accept_token, second.accept_token)
        self.assertFalse(t.accepts(first.accept_token))
        self.assertTrue(t.accepts(second.accept_token))


class ReminderTest(unittest.TestCase):
    def test_due_once_after_delay(self):
        t = PhaseTracker()
        t.update("ReadyCheck")
        start = t.ready_since
        self.assertFalse(t.reminder_due(5, now=start + 4.9))
        self.assertTrue(t.reminder_due(5, now=start + 5.0))
        t.reminded = True
        self.assertFalse(t.reminder_due(5, now=start + 6))

    def test_disabled_and_reset(self):
        t = PhaseTracker()
        t.update("ReadyCheck")
        self.assertFalse(t.reminder_due(0, now=t.ready_since + 100))
        t.update("Matchmaking")
        self.assertFalse(t.reminder_due(5, now=10**9))


class FakeClient:
    def __init__(self, phases, ready_check=None):
        self.phases = list(phases)
        self.current = None
        self.accepted = 0
        self.ready = ready_check or {"state": "InProgress", "playerResponse": "None"}

    def gameflow_phase(self):
        if not self.phases:
            raise ClientNotRunning("closed")
        p = self.phases.pop(0)
        if isinstance(p, Exception):
            raise p
        self.current = p
        return p

    def ready_check(self):
        return self.ready

    def accept_ready_check(self):
        self.accepted += 1
        self.ready = {"state": "InProgress", "playerResponse": "Accepted"}


class RecordingNotifier:
    def __init__(self, fail=False):
        self.sent = []
        self.tokens = []
        self.fail = fail

    def send(self, title, message, urgent=False, accept_token=None):
        self.sent.append(title)
        self.tokens.append(accept_token)
        if self.fail:
            raise OSError("network down")


class RunLoopTest(unittest.TestCase):
    def test_follows_client_restart(self):
        clients = [
            FakeClient(["Matchmaking", "ReadyCheck", ClientNotRunning("restart")]),
            FakeClient(["Matchmaking", "ReadyCheck"]),
        ]

        def connect():
            if not clients:
                raise ClientNotRunning("no lockfile")
            return clients.pop(0)

        n = RecordingNotifier()
        run(n, Settings(), sleep=lambda s: None, connect=connect, max_loops=8, send=sync_send)
        self.assertEqual(n.sent, ["マッチが見つかりました"] * 2)

    def test_notify_failure_does_not_stop_loop(self):
        client = FakeClient(["ReadyCheck", "Matchmaking", "ReadyCheck"])
        n = RecordingNotifier(fail=True)
        run(n, Settings(), sleep=lambda s: None, connect=lambda: client, max_loops=3, send=sync_send)
        self.assertEqual(len(n.sent), 2)

    def test_phone_accept_accepts_current_match_once(self):
        client = FakeClient(["Matchmaking", "ReadyCheck", "ReadyCheck", "ReadyCheck"])
        n = RecordingNotifier()
        inbox = []

        def tokens():
            out, inbox[:] = list(inbox), []
            return out

        def sleep(_):
            # 通知が届いた直後に、スマホで承諾ボタンを2回押したことにする
            if client.current == "ReadyCheck" and not client.accepted and n.tokens[-1]:
                inbox.extend([n.tokens[-1], n.tokens[-1]])

        def wait(_):
            sleep(_)
            return tokens()

        run(n, Settings(), connect=lambda: client, max_loops=4,
            wait_for_tokens=wait, send=sync_send)
        self.assertEqual(client.accepted, 1)
        self.assertIn("承諾しました", n.sent)

    def test_confirmation_is_high_priority(self):
        client = FakeClient(["ReadyCheck", "ReadyCheck"])
        n = RecordingNotifier()
        urgent = {}
        orig = n.send

        def send(title, message, u=False, accept_token=None):
            urgent[title] = u
            orig(title, message, u, accept_token)

        n.send = send
        run(n, Settings(), connect=lambda: client, max_loops=2,
            wait_for_tokens=lambda _: [t for t in n.tokens[:1] if t], send=sync_send)
        self.assertTrue(urgent.get("承諾しました"))

    def test_reminder_sent_when_not_answered(self):
        client = FakeClient(["ReadyCheck", "ReadyCheck", "ReadyCheck"])
        n = RecordingNotifier()
        run(n, Settings(remind_after=0.001), connect=lambda: client, max_loops=3,
            wait_for_tokens=lambda _: (time.sleep(0.01), [])[1], send=sync_send)
        self.assertEqual(n.sent, ["マッチが見つかりました", "まだ承諾していません"])
        self.assertTrue(n.tokens[1])  # 再通知にも承諾ボタンが付く

    def test_no_reminder_after_accept(self):
        client = FakeClient(["ReadyCheck", "ReadyCheck", "ReadyCheck"],
                            ready_check={"state": "InProgress", "playerResponse": "Accepted"})
        n = RecordingNotifier()
        run(n, Settings(remind_after=0.001), connect=lambda: client, max_loops=3,
            wait_for_tokens=lambda _: (time.sleep(0.01), [])[1], send=sync_send)
        self.assertEqual(n.sent, ["マッチが見つかりました"])

    def test_stale_token_is_ignored(self):
        client = FakeClient(["ReadyCheck", "Matchmaking", "ReadyCheck", "ReadyCheck"])
        n = RecordingNotifier()
        inbox = []
        state = {"first": None}

        def tokens():
            out, inbox[:] = list(inbox), []
            return out

        def sleep(_):
            if state["first"] is None and n.tokens:
                state["first"] = n.tokens[0]
            if client.current == "ReadyCheck" and len(n.sent) == 2:
                inbox.append(state["first"])  # 前のマッチの通知のボタン

        def wait(_):
            sleep(_)
            return tokens()

        run(n, Settings(), connect=lambda: client, max_loops=4,
            wait_for_tokens=wait, send=sync_send)
        self.assertEqual(client.accepted, 0)

    def test_does_not_accept_if_already_answered(self):
        client = FakeClient(["ReadyCheck", "ReadyCheck"],
                            ready_check={"state": "InProgress", "playerResponse": "Accepted"})
        n = RecordingNotifier()
        inbox = []

        def tokens():
            out, inbox[:] = list(inbox), []
            return out

        def wait(_):
            inbox.extend(t for t in n.tokens[:1] if t)
            return tokens()

        run(n, Settings(), connect=lambda: client, max_loops=2, wait_for_tokens=wait, send=sync_send)
        self.assertEqual(client.accepted, 0)


if __name__ == "__main__":
    unittest.main()
