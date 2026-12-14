import base64
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from notifier.lcu import ClientNotRunning, LcuClient, find_lockfile, parse_lockfile


class ParseLockfileTest(unittest.TestCase):
    def test_parses_fields(self):
        info = parse_lockfile("LeagueClient:12345:54321:s3cr3t:https\n")
        self.assertEqual(info.pid, 12345)
        self.assertEqual(info.port, 54321)
        self.assertEqual(info.password, "s3cr3t")
        self.assertEqual(info.base_url, "https://127.0.0.1:54321")
        expected = "Basic " + base64.b64encode(b"riot:s3cr3t").decode()
        self.assertEqual(info.auth_header, expected)

    def test_rejects_bad_format(self):
        with self.assertRaises(ValueError):
            parse_lockfile("garbage")


class FindLockfileTest(unittest.TestCase):
    def test_configured_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lockfile"
            p.write_text("x")
            self.assertEqual(find_lockfile(str(p)), p)

    def test_missing(self):
        self.assertIsNone(find_lockfile("/nonexistent/lockfile"))


class FakeLcu(BaseHTTPRequestHandler):
    phase = "ReadyCheck"
    seen_auth = None

    def do_GET(self):
        type(self).seen_auth = self.headers.get("Authorization")
        if self.path == "/lol-gameflow/v1/gameflow-phase":
            body = json.dumps(type(self).phase).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


class LcuClientTest(unittest.TestCase):
    def test_reads_phase_with_auth(self):
        server = HTTPServer(("127.0.0.1", 0), FakeLcu)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            port = server.server_address[1]
            info = parse_lockfile(f"LeagueClient:1:{port}:pw:http")
            client = LcuClient(info)
            self.assertEqual(client.gameflow_phase(), "ReadyCheck")
            self.assertEqual(FakeLcu.seen_auth, info.auth_header)
        finally:
            server.shutdown()
            server.server_close()

    def test_closed_port_raises_not_running(self):
        server = HTTPServer(("127.0.0.1", 0), FakeLcu)
        port = server.server_address[1]
        server.server_close()
        client = LcuClient(parse_lockfile(f"LeagueClient:1:{port}:pw:http"), timeout=1)
        with self.assertRaises(ClientNotRunning):
            client.gameflow_phase()


if __name__ == "__main__":
    unittest.main()
