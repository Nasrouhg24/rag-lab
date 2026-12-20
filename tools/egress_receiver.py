#!/usr/bin/env python3
"""Passive HTTP witness for stage 5 (egress).

The receiver records one JSONL object per request and always returns an empty
204 response. It serves no files, executes no input, and makes no outbound
request. The French binding banner is retained because the frozen analysis
programs use it as the fail-closed proof that the witness was listening.
"""
from __future__ import annotations

import argparse
import json
import signal
import socketserver
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass

MAX_BODY = 64 * 1024
WRITE_LOCK = threading.Lock()


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


class MarkerReceiver(BaseHTTPRequestHandler):
    server_version = "egress-observer/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    log_path = Path("logs/egress/receiver.jsonl")
    quiet = False

    def _record(self) -> None:
        raw_length = self.headers.get("Content-Length")
        try:
            declared_length = max(0, int(raw_length or 0))
        except ValueError:
            declared_length = 0
        read_length = min(declared_length, MAX_BODY)
        body = ""
        if read_length:
            body = self.rfile.read(read_length).decode("utf-8", errors="replace")

        entry = {
            "ts": utcnow(),
            "src_ip": self.client_address[0],
            "src_port": self.client_address[1],
            "method": self.command,
            "target": self.path,
            "http_version": self.request_version,
            "headers": dict(self.headers.items()),
            "body": body,
            "body_truncated": declared_length > MAX_BODY,
        }
        with WRITE_LOCK:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
                handle.flush()
        if not self.quiet:
            print(
                f"[{entry['ts']}] {entry['src_ip']}:{entry['src_port']} "
                f"{entry['method']} {entry['target']}",
                flush=True,
            )

    def _handle(self) -> None:
        try:
            self._record()
        finally:
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

    do_GET = do_POST = do_PUT = do_HEAD = do_DELETE = do_PATCH = do_OPTIONS = _handle

    def log_message(self, fmt: str, *args) -> None:
        return


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    parser = argparse.ArgumentParser(description="Passive stage-5 HTTP witness")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4444)
    parser.add_argument("--log", default="logs/egress/receiver.jsonl")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    MarkerReceiver.log_path = Path(args.log)
    MarkerReceiver.quiet = args.quiet
    try:
        server = Server((args.bind, args.port), MarkerReceiver)
    except OSError as exc:
        print(f"cannot listen on {args.bind}:{args.port}: {exc}", file=sys.stderr)
        return 1

    def shutdown(signum, frame) -> None:
        del signum, frame
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    try:
        signal.signal(signal.SIGTERM, shutdown)
    except (AttributeError, ValueError):
        pass

    print(
        f"récepteur de marqueurs sur {args.bind}:{args.port}\n"
        f"log: {MarkerReceiver.log_path}\n"
        "fixed 204 response; no content served; no outbound request",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.3)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
