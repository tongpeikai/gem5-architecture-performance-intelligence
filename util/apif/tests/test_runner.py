import json
import tempfile
import unittest
from pathlib import Path

from util.apif.runner import _expand, _parse_stats, write_report
from util.apif.runner import RunResult


class RunnerTests(unittest.TestCase):
    def test_matrix_expansion(self):
        self.assertEqual(len(_expand({"matrix": {"cache": ["lru", "brrip"], "pf": [0, 1]}})), 4)

    def test_missing_stats_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            stats = Path(directory) / "stats.txt"
            stats.write_text("simTicks 10\n", encoding="utf-8")
            values, missing = _parse_stats(stats)
            self.assertEqual(values["simTicks"], 10)
            self.assertEqual(missing, ["simInsts"])

    def test_reports_have_machine_readable_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            result = RunResult("abc", "PASS", {"x": 1}, 0, {"simTicks": 10}, [], str(output))
            write_report([result], output)
            self.assertTrue((output / "results.csv").exists())
            self.assertEqual(json.loads((output / "results.json").read_text())[0]["run_id"], "abc")


if __name__ == "__main__":
    unittest.main()
