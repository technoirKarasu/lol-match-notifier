import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from notifier import config_store as cs


class TopicTest(unittest.TestCase):
    def test_generated_topic_is_valid_and_random(self):
        topics = {cs.generate_topic() for _ in range(50)}
        self.assertEqual(len(topics), 50)
        for t in topics:
            self.assertTrue(cs.is_valid_topic(t), t)
            self.assertRegex(t, r"^lol-[a-z2-9]{4}-[a-z2-9]{4}-[a-z2-9]{4}$")
            self.assertNotRegex(t[4:], r"[01oil]")

    def test_invalid_topics(self):
        for bad in ["", "a b", "日本語", "x" * 65, "a/b"]:
            self.assertFalse(cs.is_valid_topic(bad), bad)


class DumpTest(unittest.TestCase):
    def test_round_trip_with_windows_path(self):
        cfg = dict(cs.DEFAULTS)
        cfg.update(
            ntfy_topic="lol-abcd-efgh-jkmn",
            lockfile_path=r'E:\Games\Riot "Games"\League of Legends\lockfile',
            remind_after=5,
            poll_interval=0.25,
            phone_accept=False,
        )
        back = tomllib.loads(cs.dump_config(cfg))
        self.assertEqual(back, cfg)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "config.toml"
            cfg = dict(cs.DEFAULTS, ntfy_topic="lol-aaaa-bbbb-cccc")
            cs.save_config(path, cfg)
            self.assertEqual(cs.load_config(path)["ntfy_topic"], "lol-aaaa-bbbb-cccc")
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_load_or_default_makes_topic(self):
        cfg = cs.load_or_default(Path("/nonexistent/config.toml"))
        self.assertTrue(cs.is_valid_topic(cfg["ntfy_topic"]))
        self.assertTrue(cfg["phone_accept"])

    def test_load_or_default_keeps_existing(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.toml"
            path.write_text('ntfy_topic = "mine"\nlockfile_path = \'C:\\x\\lockfile\'\n', encoding="utf-8")
            cfg = cs.load_or_default(path)
            self.assertEqual(cfg["ntfy_topic"], "mine")
            self.assertEqual(cfg["lockfile_path"], "C:\\x\\lockfile")
            self.assertEqual(cfg["remind_after"], 5)


class AppDirTest(unittest.TestCase):
    def test_source_uses_cwd(self):
        self.assertEqual(cs.app_dir(), Path.cwd())

    def test_frozen_uses_appdata(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.dict(os.environ, {"APPDATA": "/tmp/appdata"}):
            self.assertEqual(cs.app_dir(), Path("/tmp/appdata") / "LoLMatchNotifier")


class SettingsTest(unittest.TestCase):
    def test_settings_from_config(self):
        s = cs.settings_from_config({"poll_interval": 0.5, "remind_after": 0, "lockfile_path": ""})
        self.assertEqual(s.poll_interval, 0.5)
        self.assertEqual(s.remind_after, 0)
        self.assertIsNone(s.lockfile_path)


if __name__ == "__main__":
    unittest.main()
