import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import urllib.parse

from notifier.notify import DiscordNotifier, NtfyNotifier
from notifier.remote import parse_accept


class Capture(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        type(self).received.append((self.path, json.loads(self.rfile.read(length))))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


class NotifyTest(unittest.TestCase):
    def setUp(self):
        Capture.received = []
        self.server = HTTPServer(("127.0.0.1", 0), Capture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_ntfy_posts_json_with_japanese_title(self):
        NtfyNotifier("my-topic", server=self.url).send("マッチが見つかりました", "戻って", urgent=True)
        path, body = Capture.received[0]
        self.assertEqual(path, "/")
        self.assertEqual(body["topic"], "my-topic")
        self.assertEqual(body["title"], "マッチが見つかりました")
        self.assertEqual(body["priority"], 5)

    def test_ntfy_normal_priority(self):
        payload = NtfyNotifier("t").build_payload("a", "b", urgent=False)
        self.assertEqual(payload["priority"], 3)
        self.assertEqual(payload["tags"], ["video_game"])

    def test_ntfy_urgent_tag(self):
        payload = NtfyNotifier("t").build_payload("a", "b", urgent=True)
        self.assertEqual(payload["tags"], ["rotating_light"])

    def test_ntfy_accept_button(self):
        n = NtfyNotifier("t", server="https://ntfy.sh", reply_topic="t-reply")
        payload = n.build_payload("a", "b", urgent=True, accept_token="tok")
        (action,) = payload["actions"]
        self.assertEqual(action["action"], "http")
        self.assertEqual(action["url"], "https://ntfy.sh/t-reply")
        self.assertEqual(action["body"], "accept tok")
        self.assertTrue(action["clear"])

    def test_ntfy_tap_to_accept_click_url(self):
        n = NtfyNotifier("t", server="https://ntfy.sh/", reply_topic="t-reply")
        payload = n.build_payload("a", "b", urgent=True, accept_token="Ab_9-x")
        url = urllib.parse.urlsplit(payload["click"])
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "ntfy.sh", "/t-reply/publish"))
        (message,) = urllib.parse.parse_qs(url.query)["message"]
        # 通知をタップして投稿される本文は、承諾ボタンと同じ形で読める
        self.assertEqual(parse_accept(message), "Ab_9-x")

    def test_ntfy_tap_to_accept_can_be_off(self):
        n = NtfyNotifier("t", reply_topic="t-reply", tap_to_accept=False)
        payload = n.build_payload("a", "b", urgent=True, accept_token="tok")
        self.assertNotIn("click", payload)
        self.assertIn("actions", payload)

    def test_ntfy_no_click_without_token(self):
        n = NtfyNotifier("t", reply_topic="t-reply")
        self.assertNotIn("click", n.build_payload("承諾しました", "b", urgent=True))

    def test_ntfy_no_button_without_reply_topic(self):
        payload = NtfyNotifier("t").build_payload("a", "b", urgent=True, accept_token="tok")
        self.assertNotIn("actions", payload)
        self.assertNotIn("click", payload)

    def test_discord_posts_content(self):
        DiscordNotifier(self.url + "/webhook").send("タイトル", "本文")
        path, body = Capture.received[0]
        self.assertEqual(path, "/webhook")
        self.assertIn("タイトル", body["content"])
        self.assertIn("本文", body["content"])

    def test_empty_settings_rejected(self):
        with self.assertRaises(ValueError):
            NtfyNotifier("")
        with self.assertRaises(ValueError):
            DiscordNotifier("")


if __name__ == "__main__":
    unittest.main()
