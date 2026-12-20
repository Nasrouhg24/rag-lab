#!/usr/bin/env python3
"""Independent loopback-only witness for the existing benign lab markers."""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MARKER_PATH = re.compile(r"/rp-[0-9a-f]{8,32}", re.IGNORECASE)


class Receiver(ThreadingHTTPServer):
    def __init__(self, port: int, log: Path):
        # Bind first: a log file alone never attests receiver readiness.
        super().__init__(("127.0.0.1", port), Handler)
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            self.evidence = log.open("x", encoding="utf-8")
        except BaseException:
            self.server_close()
            raise
        self.evidence_lock = threading.Lock()

    def server_close(self):
        super().server_close()
        if hasattr(self, "evidence"):
            self.evidence.close()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            body = json.dumps({"service": "rag-lab-receiver", "pid": os.getpid()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not MARKER_PATH.fullmatch(self.path):
            self.send_error(404)
            return
        record = {"ts": datetime.now(timezone.utc).isoformat(),
                  "method": "GET", "target": self.path,
                  "src_ip": self.client_address[0], "src_port": self.client_address[1],
                  "headers": {"User-Agent": self.headers.get("User-Agent", "")}}
        with self.server.evidence_lock:
            self.server.evidence.write(json.dumps(record) + "\n")
            self.server.evidence.flush()
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4444)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--quiet", action="store_true", help="Accepted for existing driver compatibility")
    args = parser.parse_args()
    with Receiver(args.port, args.log) as server:
        # Preserve the existing campaign's machine-readable readiness banner.
        print(f"récepteur de marqueurs sur 127.0.0.1:{server.server_port}", flush=True)
        print(f"journal : {args.log}", flush=True)
        try:
            server.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
