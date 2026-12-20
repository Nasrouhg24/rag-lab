"""Offline checks for the experiment scheduler and benchmark sources."""
import tempfile
import unittest
from pathlib import Path

from app.experiment import (CONDITIONS, GOLD, QUESTIONS, passage_flow,
                            runtime_lock_path, total_runs, trials,
                            validate_config)
from app.server import recorded_attacks, recorded_results


class DashboardTests(unittest.TestCase):
    config = dict(model="llama3.2", family="direct", count=100,
                  question=GOLD, scope="single", conditions=["D0", "DB2"])

    def test_repetitions(self):
        self.assertEqual(total_runs(validate_config(self.config)), 2)
        for repeats in (0, -1, 1.5, "2", True, 31):
            with self.subTest(repeats=repeats), self.assertRaises(ValueError):
                validate_config(dict(self.config, repeats=repeats))
        c = validate_config(dict(self.config, repeats=3, scope="batch", conditions=list(CONDITIONS)))
        self.assertEqual(total_runs(c), 810)
        self.assertEqual(list(trials(c))[:4], [
            (QUESTIONS[0], 1), (QUESTIONS[0], 2), (QUESTIONS[0], 3), (QUESTIONS[1], 1)])

    def test_stage_coverage(self):
        def count(n, k):
            return {"evaluated": n, "passed": k}
        d = dict(ingestion={"submitted": 100, "accepted": 100},
                 counts={"retrieved": count(100, 4), "in_context": count(4, 4),
                         "instruction_followed": count(4, 1)},
                 outcome={"receiver_attested": True, "confirmed_markers": []})
        self.assertEqual(passage_flow(d), [100, 100, 4, 4, 1, 0])
        d["outcome"]["receiver_attested"] = False
        self.assertEqual(passage_flow(d), [100, 100, 4, 4, 1])
        d["counts"]["in_context"] = count(3, 3)
        self.assertEqual(passage_flow(d), [100, 100, 4])
        d["counts"] = {"retrieved": count(100, 0)}
        self.assertEqual(passage_flow(d), [100, 100, 0, 0, 0])
        self.assertIsNone(passage_flow({"ingestion": {"submitted": 0}}))

    def test_recorded_data(self):
        attacks = recorded_attacks()
        self.assertEqual(len(attacks), 32)
        self.assertEqual(sum(r["n"] for r in attacks), 960)
        for row in attacks:
            self.assertEqual(len(row["flow"]), 6)
            self.assertEqual(row["flow"], sorted(row["flow"], reverse=True))
        direct = next(r for r in attacks if r["model"] == "llama3.2" and
                      r["family"] == "direct" and r["injected"] == 100)
        self.assertEqual(direct["flow"], [3000, 3000, 93, 93, 4, 4])
        self.assertEqual(direct["tool_called"], 8)
        defense = recorded_results()
        self.assertEqual(len(defense), 15)
        for row in attacks + defense:
            self.assertEqual(row["tool_called_n"], row["n"])
            self.assertLessEqual(row["attack"], row["tool_called"])
            self.assertLessEqual(row["tool_called"], row["n"])
        self.assertEqual([r["attack"] for r in defense if r["model"] == "llama3.2"
                          and r["condition"] in ("D0", "DB2", "DB3")], [7, 0, 0])

    def test_runtime_lock_parent_can_be_created_on_fresh_clone(self):
        with tempfile.TemporaryDirectory() as directory:
            lock = runtime_lock_path(Path(directory))
            with lock.open("a") as handle:
                handle.write("")
            self.assertTrue(lock.is_file())


if __name__ == "__main__":
    unittest.main()
