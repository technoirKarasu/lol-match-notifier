import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from notifier.remote import ReplyListener, parse_accept


class ParseAcceptTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_accept("accept abc123\n"), "abc123")

    def test_invalid(self):
        for body in ["", "accept", "decline abc", "accept a b", "hello"]:
            self.assertIsNone(parse_accept(body))


class HandleLineTest(unittest.TestCase):
    def test_only_message_events(self):
        l = ReplyListener("https://example.invalid", "t")
        l.handle_line(json.dumps({"event": "open"}))
        l.handle_line(json.dumps({"event": "keepalive"}))
        l.handle_line("not json")
        l.handle_line(json.dumps({"event": "message", "message": "accept tok1"}))
        l.handle_line(json.dumps({"event": "message", "message": "something else"}))
        self.assertEqual(l.drain(), ["tok1"])
        self.assertEqual(l.drain(), [])


class FakeNtfyStream(BaseHTTPRequestHandler):
    path_seen = None

    def do_GET(self):
        type(self).path_seen = self.path
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for ev in [{"event": "open"}, {"event": "message", "message": "accept xyz"}]:
            self.wfile.write((json.dumps(ev) + "\n").encode())
            self.wfile.flush()
        time.sleep(0.3)

    def log_message(self, *a):
        pass


class StreamTest(unittest.TestCase):
    def test_subscribes_and_receives(self):
        server = HTTPServer(("127.0.0.1", 0), FakeNtfyStream)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            l = ReplyListener(f"http://127.0.0.1:{server.server_address[1]}", "my-reply", timeout=2).start()
            deadline = time.time() + 3
            got = []
            while time.time() < deadline and not got:
                got = l.drain()
                time.sleep(0.05)
            l.stop()
            self.assertEqual(got[:1], ["xyz"])
            self.assertEqual(FakeNtfyStream.path_seen, "/my-reply/json")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
