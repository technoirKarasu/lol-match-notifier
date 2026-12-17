import os
import tempfile
import unittest
from pathlib import Path

from notifier.__main__ import ConfigError, SingleInstance, build_notifier, load_config, reply_topic, write_pid


class ReplyTopicTest(unittest.TestCase):
    def test_default_suffix(self):
        self.assertEqual(reply_topic({"ntfy_topic": "abc", "phone_accept": True}), "abc-reply")

    def test_custom(self):
        cfg = {"ntfy_topic": "abc", "phone_accept": True, "ntfy_reply_topic": "zzz"}
        self.assertEqual(reply_topic(cfg), "zzz")

    def test_disabled(self):
        self.assertIsNone(reply_topic({"ntfy_topic": "abc"}))
        self.assertIsNone(reply_topic({"method": "discord", "phone_accept": True}))


class BuildNotifierTest(unittest.TestCase):
    def test_tap_to_accept_default_on(self):
        n = build_notifier({"ntfy_topic": "abc", "phone_accept": True})
        self.assertTrue(n.tap_to_accept)

    def test_tap_to_accept_off(self):
        n = build_notifier({"ntfy_topic": "abc", "phone_accept": True, "tap_to_accept": False})
        self.assertFalse(n.tap_to_accept)


class ConfigErrorTest(unittest.TestCase):
    def test_missing_file(self):
        with self.assertRaises(ConfigError):
            load_config(Path("no-such-config.toml"))

    def test_bad_windows_path(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.toml"
            path.write_text('lockfile_path = "C:\\Riot Games\\x"\n', encoding="utf-8")
            with self.assertRaises(ConfigError) as cm:
                load_config(path)
            self.assertIn("シングルクォート", str(cm.exception))

    def test_unknown_method(self):
        with self.assertRaises(ConfigError):
            build_notifier({"method": "line"})


class BackgroundTest(unittest.TestCase):
    def test_single_instance(self):
        with tempfile.TemporaryDirectory() as d:
            first = SingleInstance(Path(d) / "notifier.lock")
            second = SingleInstance(Path(d) / "notifier.lock")
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()
            self.assertTrue(second.acquire())
            second.release()

    def test_pid_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "notifier.pid"
            write_pid(path)
            self.assertEqual(path.read_text(encoding="ascii"), str(os.getpid()))


if __name__ == "__main__":
    unittest.main()
