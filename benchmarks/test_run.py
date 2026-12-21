"""Focused harness protocol tests. Run with python3 -m unittest benchmarks/test_run.py."""
import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from benchmarks.run import append_record, classify_completion, make_handler


class CompletionProtocolTests(unittest.TestCase):
    def test_completion_before_enter_boundary_is_invalid(self):
        start_ns = 2_000_000_000
        completed_ns = start_ns - 1
        self.assertEqual(classify_completion(start_ns, completed_ns, 120), "invalid")

    def test_completion_at_start_boundary_succeeds(self):
        start_ns = 2_000_000_000
        self.assertEqual(classify_completion(start_ns, start_ns, 120), "success")

    def test_completion_within_window_succeeds(self):
        start_ns = 2_000_000_000
        self.assertEqual(classify_completion(start_ns, start_ns + 1, 120), "success")

    def test_completion_after_window_times_out(self):
        start_ns = 2_000_000_000
        deadline_ns = start_ns + int(120 * 1e9)
        self.assertEqual(classify_completion(start_ns, deadline_ns + 1, 120), "timeout")

    def test_missing_completion_times_out(self):
        self.assertEqual(classify_completion(2_000_000_000, None, 120), "timeout")

    def server(self, token):
        state = {"completed_ns": None}
        lock = threading.Lock()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(token, state, lock))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread, state

    def post(self, server, token):
        request = Request(f"http://127.0.0.1:{server.server_address[1]}/complete/{token}",
                          data=b'{"status":"Ready"}', method="POST",
                          headers={"Content-Type": "application/json"})
        return urlopen(request, timeout=2)

    def get(self, server, path):
        return urlopen(f"http://127.0.0.1:{server.server_address[1]}{path}", timeout=2)

    def test_exact_fixture_route_serves_html(self):
        server, thread, _ = self.server("get-token")
        try:
            with self.get(server, "/fixture/get-token") as response:
                self.assertEqual(response.status, 200)
                self.assertIn("text/html", response.headers["Content-Type"])
                self.assertIn(b"Not ready", response.read())
            for path in ("/fixture/other", "/fixture/get-token/extra", "/fixture/../run.py"):
                with self.assertRaises(HTTPError):
                    self.get(server, path)
        finally:
            self.stop(server, thread)

    def stop(self, server, thread):
        server.shutdown()
        server.server_close()
        thread.join()

    def test_success_records_monotonic_completion(self):
        server, thread, state = self.server("one")
        try:
            with self.post(server, "one") as response:
                self.assertEqual(response.status, 204)
            self.assertIsInstance(state["completed_ns"], int)
        finally:
            self.stop(server, thread)

    def test_timeout_has_no_completion_event(self):
        server, thread, state = self.server("timeout")
        try:
            deadline = time.monotonic() + 0.03
            while time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertIsNone(state["completed_ns"])
        finally:
            self.stop(server, thread)

    def test_reset_isolation_and_append_only_jsonl(self):
        first, first_thread, first_state = self.server("first")
        second, second_thread, second_state = self.server("second")
        try:
            with self.post(first, "first"):
                pass
            with self.assertRaises(HTTPError):
                self.post(second, "first")
            self.assertIsNone(second_state["completed_ns"])
            self.assertIsNotNone(first_state["completed_ns"])
        finally:
            self.stop(first, first_thread)
            self.stop(second, second_thread)
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.jsonl"
            append_record(path, {"attempt": 1})
            append_record(path, {"attempt": 2})
            self.assertEqual([json.loads(line)["attempt"] for line in path.read_text().splitlines()], [1, 2])


if __name__ == "__main__":
    unittest.main()
