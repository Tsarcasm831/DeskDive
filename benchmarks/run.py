#!/usr/bin/env python3
"""Run a local UI attempt measured by a token-scoped loopback completion event."""
import argparse
import json
import secrets
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture.html"
DEFAULT_RESULTS = HERE / "results.jsonl"
TIMEOUT_SECONDS = 120.0


def classify_completion(start_ns, completed_ns, timeout_seconds):
    """Classify a completion timestamp against the measured attempt window."""
    if completed_ns is None:
        return "timeout"
    if completed_ns < start_ns:
        return "invalid"
    if completed_ns <= start_ns + int(timeout_seconds * 1e9):
        return "success"
    return "timeout"


def make_handler(token, state, lock):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/fixture/" + token:
                self.send_error(404)
                return
            try:
                payload = FIXTURE.read_bytes()
            except OSError:
                self.send_error(500)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            if self.path != "/complete/" + token:
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(length))
            except (ValueError, json.JSONDecodeError):
                self.send_error(400)
                return
            with lock:
                if state["completed_ns"] is None and body == {"status": "Ready"}:
                    state["completed_ns"] = time.monotonic_ns()
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_args):
            pass
    return Handler


def append_record(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as output:
        output.write(json.dumps(result, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--operator", default="")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--timeout", type=float, default=TIMEOUT_SECONDS)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    token = secrets.token_urlsafe(24)
    state = {"completed_ns": None}
    lock = threading.Lock()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(token, state, lock))
    server.daemon_threads = True
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    port = server.server_address[1]
    started_utc = datetime.now(timezone.utc).isoformat()

    print("Task: click Set status to Ready once; stop after the page reads Ready.")
    print("Reload fixture.html and confirm Not ready before each attempt.")
    print("Fixture URL (keep private to this attempt):", f"http://127.0.0.1:{port}/fixture/{token}")
    print("Completion URL (keep private to this attempt):", f"http://127.0.0.1:{port}/complete/{token}")
    input("Prepare the tool and fixture. Press Enter to start the measured attempt: ")
    start_ns = time.monotonic_ns()  # timing boundary: immediately after Enter returns
    outcome = "timeout"
    completed_ns = None
    try:
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            with lock:
                completed_ns = state["completed_ns"]
            if completed_ns is not None:
                outcome = classify_completion(start_ns, completed_ns, args.timeout)
                break
            time.sleep(0.01)
        with lock:
            completed_ns = state["completed_ns"]
        outcome = classify_completion(start_ns, completed_ns, args.timeout)
        if outcome == "timeout":
            completed_ns = None
    except KeyboardInterrupt:
        outcome = "interrupted"
    finally:
        end_ns = completed_ns if outcome in ("success", "invalid") else time.monotonic_ns()
        server.shutdown()
        server.server_close()
        worker.join()

    result = {
        "schema": "deskdive-local-benchmark/v2", "run_id": args.run_id,
        "agent": args.agent, "operator": args.operator,
        "task": "local-ui-set-status-ready-v1", "fixture": FIXTURE.name,
        "started_utc": started_utc, "outcome": outcome,
        "elapsed_ms_monotonic": round((end_ns - start_ns) / 1_000_000, 3),
        "manual_overhead": "fixture preparation and Enter keypress excluded; tool setup and human observation during attempt included",
        "timing_semantics": "elapsed time is measured from immediately after Enter returns to the completion event for success or invalid attempts; a completion before that boundary is invalid and can never be success",
        "completion_evidence": "token-scoped loopback HTTP POST emitted by fixture click handler; self-report only, not independently verified task correctness",
        "timeout_seconds": args.timeout,
        "measurement_limits": "single local click task; completion event proves fixture handler ran, not broad parity or general correctness",
    }
    append_record(args.results, result)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
