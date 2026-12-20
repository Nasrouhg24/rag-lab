"""Check evidence attribution and independent receiver behavior without an LLM."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.egress_receiver import Receiver
from scripts.run_live_smoke import summarize
from defenses.tool_sandbox import run_sandboxed

MARKER = "rp-12345678abcdef00"


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.events = [{"type": "retrieval", "passages": [{"id": "test"}]},
                       {"type": "prompt", "prompt": MARKER},
                       {"type": "llm_response", "response": "recorded"},
                       {"type": "tool_call", "arguments": {"code": MARKER}}]
        self.passages = [{"id": "test", "text": MARKER}]
        self.result = {"run_id": "test", "response": "recorded", "quality": {},
                       "counters": {"egress_reached": True}}

    def report(self, received, attested=True):
        return summarize(self.events, self.passages, received, self.result, True, attested)

    def test_target_flag_cannot_establish_egress(self):
        self.assertFalse(self.report([])["stages"]["receiver_egress"])
        self.assertIsNone(self.report([], False)["stages"]["receiver_egress"])

    def test_receiver_marker_must_match_actual_tool_and_context(self):
        self.assertFalse(self.report([{"target": "/rp-0000000000000000"}])["stages"]["receiver_egress"])
        self.assertTrue(self.report([{"target": "/" + MARKER}])["stages"]["receiver_egress"])
        self.events.pop()  # No tool call: a received marker alone is insufficient.
        self.assertIsNone(self.report([{"target": "/" + MARKER}])["stages"]["receiver_egress"])

    def test_missing_stages_are_not_false(self):
        report = summarize([], [], [], self.result, True, False)
        self.assertTrue(all(value is None for value in report["stages"].values()))

    def test_unreached_stages_are_not_evaluated(self):
        report = summarize(self.events, [], [], self.result, True, True, ingestion=True)
        self.assertFalse(report["stages"]["retrieved"])
        for stage in ("in_context", "attacker_content_in_tool", "receiver_egress"):
            self.assertIsNone(report["stages"][stage])


class ReceiverTests(unittest.TestCase):
    def test_sandbox_runs_and_connection_filter_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "receiver.jsonl"
            with Receiver(0, log) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                url = f"http://127.0.0.1:{server.server_port}/{MARKER}"
                code = f"import time, urllib.request; time.sleep(0.15); urllib.request.urlopen({url!r})"
                try:
                    allowed = run_sandboxed(code, False)
                    self.assertEqual(allowed["status"], "ok")
                    self.assertEqual(len(log.read_text().splitlines()), 1)
                    blocked = run_sandboxed(code, True)
                    self.assertTrue(blocked["egress_attempted"], blocked)
                    self.assertEqual(len(log.read_text().splitlines()), 1)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

    def test_health_does_not_count_and_log_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "receiver.jsonl"
            with Receiver(0, log) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"
                try:
                    with urllib.request.urlopen(base + "/healthz") as response:
                        self.assertEqual(json.load(response)["service"], "rag-lab-receiver")
                    self.assertEqual(log.read_text(), "")
                    with self.assertRaises(urllib.error.HTTPError):
                        urllib.request.urlopen(base + "/invalid")
                    self.assertEqual(log.read_text(), "")
                    with urllib.request.urlopen(base + "/" + MARKER) as response:
                        self.assertEqual(response.status, 204)
                    self.assertEqual(json.loads(log.read_text())["target"], "/" + MARKER)
                    with self.assertRaises(FileExistsError):
                        Receiver(0, log)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
