import unittest

from notifier.__main__ import build_notifier, reply_topic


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


if __name__ == "__main__":
    unittest.main()
