import unittest

from notifier.lcu import ClientNotRunning
from notifier.watcher import PhaseTracker, Settings, run


class PhaseTrackerTest(unittest.TestCase):
    def titles(self, tracker, phases):
        out = []
        for p in phases:
            out += [t for t, _, _ in tracker.update(p)]
        return out

    def test_notifies_once_per_ready_check(self):
        t = PhaseTracker()
        phases = ["Lobby", "Matchmaking", "ReadyCheck", "ReadyCheck", "ReadyCheck", "ChampSelect"]
        self.assertEqual(self.titles(t, phases), ["マッチが見つかりました"])

    def test_notifies_again_after_requeue(self):
        t = PhaseTracker()
        phases = ["Matchmaking", "ReadyCheck", "Matchmaking", "ReadyCheck"]
        self.assertEqual(self.titles(t, phases), ["マッチが見つかりました"] * 2)

    def test_ready_check_is_urgent(self):
        (_, _, urgent), = PhaseTracker().update("ReadyCheck")
        self.assertTrue(urgent)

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


class FakeClient:
    def __init__(self, phases):
        self.phases = list(phases)

    def gameflow_phase(self):
        if not self.phases:
            raise ClientNotRunning("closed")
        p = self.phases.pop(0)
        if isinstance(p, Exception):
            raise p
        return p


class RecordingNotifier:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send(self, title, message, urgent=False):
        self.sent.append(title)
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
        run(n, Settings(), sleep=lambda s: None, connect=connect, max_loops=8)
        self.assertEqual(n.sent, ["マッチが見つかりました"] * 2)

    def test_notify_failure_does_not_stop_loop(self):
        client = FakeClient(["ReadyCheck", "Matchmaking", "ReadyCheck"])
        n = RecordingNotifier(fail=True)
        run(n, Settings(), sleep=lambda s: None, connect=lambda: client, max_loops=3)
        self.assertEqual(len(n.sent), 2)


if __name__ == "__main__":
    unittest.main()
