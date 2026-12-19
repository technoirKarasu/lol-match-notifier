"""設定画面のテスト。tkinter と画面（Windows、または Linux の Xvfb）がある環境でだけ動く。"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk
except ImportError:  # tkinter の無い Python
    tk = None


def _display_ok() -> bool:
    if tk is None:
        return False
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        return False
    try:
        tk.Tk().destroy()
        return True
    except tk.TclError:
        return False


class FakeMonitor:
    def __init__(self):
        self.running = False
        self.started = []

    def start(self, cfg):
        self.started.append(cfg)
        self.running = True

    def stop(self, timeout=3.0):
        self.running = False


@unittest.skipUnless(_display_ok(), "tkinter と画面が必要")
class AppTest(unittest.TestCase):
    def setUp(self):
        from notifier import gui

        self.gui = gui
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "config.toml"
        self.root = tk.Tk()
        self.monitor = FakeMonitor()
        self.errors = []
        patcher = mock.patch.object(gui.App, "_error", lambda _self, m: self.errors.append(m))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = gui.App(self.root, self.path, monitor=self.monitor)

    def tearDown(self):
        self.root.destroy()
        self.dir.cleanup()

    def test_save_and_start_writes_config(self):
        from notifier.config_store import load_config

        self.app.topic.set("lol-test-topi-cxyz")
        self.app.lockfile.set(r"E:\Riot Games\League of Legends\lockfile")
        self.app.save_and_start()
        cfg = load_config(self.path)
        self.assertEqual(cfg["ntfy_topic"], "lol-test-topi-cxyz")
        self.assertEqual(cfg["lockfile_path"], r"E:\Riot Games\League of Legends\lockfile")
        self.assertTrue(cfg["phone_accept"])
        self.assertEqual(len(self.monitor.started), 1)
        self.assertIn("監視中", self.app.status.get())

    def test_saved_config_starts_on_launch(self):
        self.app.topic.set("lol-aaaa-bbbb-cccc")
        self.app.save_and_start()
        root2 = tk.Tk()
        try:
            monitor2 = FakeMonitor()
            app2 = self.gui.App(root2, self.path, monitor=monitor2)
            self.assertEqual(app2.topic.get(), "lol-aaaa-bbbb-cccc")
            app2.start()
            self.assertEqual(monitor2.started[0]["ntfy_topic"], "lol-aaaa-bbbb-cccc")
        finally:
            root2.destroy()

    def test_spaces_in_pasted_topic_are_removed(self):
        self.app.topic.set(" lol-aaaa-bbbb-cccc\n")
        self.app.save_and_start()
        self.assertEqual(self.monitor.started[0]["ntfy_topic"], "lol-aaaa-bbbb-cccc")

    def test_advanced_opens_when_lol_not_found(self):
        # テスト環境には LoL が無いので、詳細設定が最初から開き、案内が出る
        self.assertTrue(self.app._adv_open)
        self.assertIn("見つかりません", self.app.folder_status.get())
        self.app.toggle_advanced()
        self.assertFalse(self.app._adv_open)

    def test_folder_found(self):
        with tempfile.TemporaryDirectory() as d:
            self.app.lockfile.set(str(Path(d) / "lockfile"))
            self.assertIn("見つかりました", self.app.folder_status.get())

    def test_client_connected_status(self):
        self.app.topic.set("lol-aaaa-bbbb-cccc")
        self.app.save_and_start()
        self.monitor.client_connected = True
        self.app.update_status()
        self.assertIn("つながっています", self.app.substatus.get())

    def test_phone_accept_is_always_on(self):
        from notifier.config_store import load_config, save_config

        save_config(self.path, {"ntfy_topic": "lol-aaaa-bbbb-cccc", "phone_accept": False})
        root2 = tk.Tk()
        try:
            app2 = self.gui.App(root2, self.path, monitor=FakeMonitor())
            app2.save_and_start()
            self.assertTrue(load_config(self.path)["phone_accept"])
        finally:
            root2.destroy()

    def test_no_test_button(self):
        texts = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    texts.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.root)
        self.assertFalse(any("テスト" in t for t in texts))
        self.assertFalse(any("スマホから承諾する" in t for t in texts))

    def test_first_run_starts_watching_right_away(self):
        from notifier.config_store import is_valid_topic, load_config

        self.app.start()
        self.assertEqual(len(self.monitor.started), 1)
        self.assertTrue(is_valid_topic(load_config(self.path)["ntfy_topic"]))
        self.assertIn("監視中", self.app.status.get())

    def test_editing_topic_reapplies(self):
        self.app.start()
        self.app.topic.set("lol-mine-mine-mine")
        self.assertIsNotNone(self.app._apply_job)  # 打ち終わるのを待ってから反映する
        self.app.apply()
        self.assertEqual(self.monitor.started[-1]["ntfy_topic"], "lol-mine-mine-mine")
        self.app.apply()  # 変わっていなければやり直さない
        self.assertEqual(len(self.monitor.started), 2)

    def test_invalid_topic_keeps_previous(self):
        self.app.topic.set("lol-good-good-good")
        self.app.apply()
        self.app.topic.set("合言葉")
        self.app.apply()
        self.assertEqual(len(self.monitor.started), 1)
        self.assertIn("英数字", self.app.topic_error.get())
        self.assertEqual(self.errors, [])

    def test_no_start_stop_button(self):
        texts = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    texts.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.root)
        self.assertNotIn("開始", texts)
        self.assertNotIn("止める", texts)

    def test_copy_topic(self):
        self.app.topic.set("lol-copy-copy-copy")
        self.app.copy_topic()
        self.assertEqual(self.root.clipboard_get(), "lol-copy-copy-copy")


@unittest.skipUnless(_display_ok(), "tkinter と画面が必要")
class SmokeTest(unittest.TestCase):
    def test_main_smoke(self):
        from notifier import gui

        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(gui.main(["--smoke", "--config", str(Path(d) / "config.toml")]), 0)


if __name__ == "__main__":
    unittest.main()
