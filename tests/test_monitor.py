import threading
import unittest

from notifier.lcu import ClientNotRunning
from notifier.monitor import Monitor
from notifier.watcher import Settings, run


class FakeListener:
    instances = []

    def __init__(self, server, topic):
        self.server, self.topic, self.stopped = server, topic, False
        FakeListener.instances.append(self)

    def start(self):
        return self

    def stop(self):
        self.stopped = True

    def wait(self, timeout):
        return []


class MonitorTest(unittest.TestCase):
    def setUp(self):
        FakeListener.instances = []

    def test_start_and_stop(self):
        started = threading.Event()
        calls = []

        def runner(notifier, settings, wait_for_tokens=None, stop=None, on_client=None):
            calls.append(wait_for_tokens)
            started.set()
            stop.wait()

        m = Monitor(runner=runner, listener_factory=FakeListener)
        m.start({"ntfy_topic": "lol-aaaa-bbbb-cccc", "phone_accept": True})
        self.assertTrue(started.wait(2))
        self.assertTrue(m.running)
        self.assertEqual(FakeListener.instances[0].topic, "lol-aaaa-bbbb-cccc-reply")
        self.assertIsNotNone(calls[0])
        m.stop()
        self.assertFalse(m.running)
        self.assertTrue(FakeListener.instances[0].stopped)

    def test_restart_replaces_previous(self):
        def runner(notifier, settings, wait_for_tokens=None, stop=None, on_client=None):
            stop.wait()

        m = Monitor(runner=runner, listener_factory=FakeListener)
        m.start({"ntfy_topic": "a", "phone_accept": True})
        m.start({"ntfy_topic": "b", "phone_accept": True})
        self.assertTrue(FakeListener.instances[0].stopped)
        self.assertFalse(FakeListener.instances[1].stopped)
        m.stop()

    def test_no_listener_without_phone_accept(self):
        def runner(notifier, settings, wait_for_tokens=None, stop=None, on_client=None):
            self.assertIsNone(wait_for_tokens)

        m = Monitor(runner=runner, listener_factory=FakeListener)
        m.start({"ntfy_topic": "a", "phone_accept": False})
        m.stop()
        self.assertEqual(FakeListener.instances, [])

    def test_bad_config_raises(self):
        m = Monitor(runner=lambda *a, **k: None, listener_factory=FakeListener)
        with self.assertRaises(Exception):
            m.start({"method": "mail"})
        self.assertFalse(m.running)


class RunStopTest(unittest.TestCase):
    def test_run_returns_quickly_when_stopped(self):
        stop = threading.Event()

        def connect():
            raise ClientNotRunning("no client")

        t = threading.Thread(target=run, args=(object(), Settings(reconnect_interval=30)), kwargs={"connect": connect, "stop": stop})
        t.start()
        stop.set()
        t.join(2)
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
