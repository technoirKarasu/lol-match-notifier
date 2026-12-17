import sys
import unittest

from notifier import autostart


class CommandLineTest(unittest.TestCase):
    def test_starts_minimized(self):
        self.assertTrue(autostart.command_line().endswith("--minimized"))


@unittest.skipUnless(sys.platform == "win32", "Windows だけ")
class RegistryTest(unittest.TestCase):
    def test_turn_on_and_off(self):
        was = autostart.is_enabled()
        try:
            autostart.set_enabled(True)
            self.assertTrue(autostart.is_enabled())
            autostart.set_enabled(False)
            self.assertFalse(autostart.is_enabled())
            autostart.set_enabled(False)  # 2回外してもエラーにならない
        finally:
            autostart.set_enabled(was)


@unittest.skipIf(sys.platform == "win32", "Windows 以外だけ")
class UnsupportedTest(unittest.TestCase):
    def test_not_supported(self):
        self.assertFalse(autostart.supported())
        self.assertFalse(autostart.is_enabled())
        with self.assertRaises(OSError):
            autostart.set_enabled(True)


if __name__ == "__main__":
    unittest.main()
