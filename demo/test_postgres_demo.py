import unittest

from demo.postgres_demo import MAX_REPEATS, load_replay, parse_repeats


class PostgreSQLDemoTests(unittest.TestCase):
    def test_repeat_validation(self):
        self.assertEqual(parse_repeats("1"), 1)
        self.assertEqual(parse_repeats(str(MAX_REPEATS)), MAX_REPEATS)
        for value in ("0", "21", "1.5", "many", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_repeats(value)

    def test_replay_has_each_presentation_condition(self):
        rows = load_replay()["rows"]
        self.assertEqual(len(rows), 6)
        self.assertEqual({row["condition"] for row in rows},
                         {"PG0_EXACT", "PGRLS_EXACT", "PGRLS_HNSW"})


if __name__ == "__main__":
    unittest.main()
