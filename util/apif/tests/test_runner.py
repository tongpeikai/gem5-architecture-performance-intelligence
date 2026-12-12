import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from util.apif.runner import (_expand, _parse_stats, compute_fairness,
                              diagnose_metrics, histogram_quantiles,
                              write_report, _experiment_run_id, run,
                              _source_identity)
from util.apif.runner import RunResult


class RunnerTests(unittest.TestCase):

    def test_fairness_uses_solo_denominator(self):
        result = compute_fairness({"c0": 2.0, "c1": 1.0}, {"c0": 4.0, "c1": 2.0})
        self.assertEqual(result["slowdown"], {"c0": 2.0, "c1": 2.0})
        self.assertAlmostEqual(result["weighted_speedup"], 1.0)
        self.assertAlmostEqual(result["ipc_distribution_fairness"], 0.9)
        self.assertAlmostEqual(result["jain_fairness"], 1.0)
        self.assertEqual(result["normalized_ipc"], {"c0": 0.5, "c1": 0.5})

    def test_fairness_reports_missing_and_zero_denominator(self):
        result = compute_fairness({"c0": 1.0, "c1": 2.0}, {"c0": 0.0})
        self.assertEqual(result["missing_cores"], ["c1"])
        self.assertEqual(result["invalid_cores"], ["c0"])
        self.assertIsNone(result["weighted_speedup"])
        self.assertIsNone(result["jain_fairness"])

    def test_fairness_distinguishes_distribution_from_normalized_fairness(self):
        result = compute_fairness({"c0": 3.0, "c1": 1.0},
                                  {"c0": 3.0, "c1": 2.0})
        self.assertLess(result["jain_fairness"], 1.0)
        self.assertLess(result["ipc_distribution_fairness"], 1.0)

    def test_fairness_rejects_non_finite_and_zero_inputs(self):
        result = compute_fairness(
            {"nan": float("nan"), "inf": float("inf"),
             "neg_inf": float("-inf"), "zero": 0.0, "ok": 2},
            {"nan": 1, "inf": 1, "neg_inf": 1, "zero": 1, "ok": 4})
        self.assertEqual(set(result["invalid_cores"]),
                         {"nan", "inf", "neg_inf"})
        self.assertIsNone(result["slowdown"]["zero"])
        self.assertEqual(result["cores"], ["ok", "zero"])
        self.assertIsNone(result["slowdown"]["zero"])
        self.assertEqual(result["normalized_ipc"]["zero"], 0.0)
        for key in ("weighted_speedup", "harmonic_speedup",
                    "ipc_distribution_fairness", "jain_fairness"):
            self.assertTrue(result[key] is None or math.isfinite(result[key]))

    def test_fairness_extreme_values_remain_finite_or_none(self):
        extreme = compute_fairness(
            {"c0": 1e308, "c1": 1e308},
            {"c0": 1.0, "c1": 1.0})
        overflow = compute_fairness(
            {f"c{i}": 1e308 for i in range(4)},
            {f"c{i}": 1.0 for i in range(4)})
        tiny = compute_fairness({"c0": 1.0}, {"c0": 1e-320})
        for result in (extreme, overflow, tiny):
            for key in ("weighted_speedup", "harmonic_speedup",
                        "ipc_distribution_fairness", "jain_fairness"):
                value = result[key]
                self.assertTrue(value is None or math.isfinite(value),
                                (key, value))
            for value in result["slowdown"].values():
                self.assertTrue(value is None or math.isfinite(value), value)
        self.assertEqual(extreme["ipc_distribution_fairness"], 1.0)
        self.assertEqual(extreme["jain_fairness"], 1.0)

    def test_runner_resume_fail_metadata_and_force(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "results"
            code = ("from pathlib import Path; p=Path(r'{run_dir}'); "
                    "m=p/'runs.txt'; m.write_text(str(int(m.read_text())+1 "
                    "if m.exists() else 1)); "
                    "(p/'stats.txt').write_text('simTicks 10\\nsimInsts 5\\n')")
            spec = root / "spec.json"
            spec.write_text(json.dumps({"command": [sys.executable, "-c", code],
                                        "matrix": {"case": [1]}}), encoding="utf-8")
            first = run(spec, root, output, resume=False)[0]
            second = run(spec, root, output, resume=True)[0]
            self.assertEqual(first.run_id, second.run_id)
            marker = Path(second.directory) / "runs.txt"
            self.assertEqual(marker.read_text(), "1")
            result_path = Path(second.directory) / "result.json"
            failed = json.loads(result_path.read_text())
            failed["status"] = "FAIL"
            result_path.write_text(json.dumps(failed), encoding="utf-8")
            run(spec, root, output, resume=True)
            self.assertEqual(marker.read_text(), "2")
            metadata_path = Path(second.directory) / "metadata.json"
            metadata = json.loads(metadata_path.read_text())
            metadata["parameters"]["case"] = 99
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            run(spec, root, output, resume=True)
            self.assertEqual(marker.read_text(), "3")
            (Path(second.directory) / "stats.txt").write_text(
                "simTicks 999\\nsimInsts 999\\n", encoding="utf-8")
            run(spec, root, output, resume=False)
            self.assertEqual(marker.read_text(), "4")
            self.assertEqual(json.loads(result_path.read_text())["stats"]["simTicks"], 10)

    def test_histogram_quantiles_and_empty_histogram(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stats.txt"
            path.write_text(
                "dram.queueDelayHist::samples 10\n"
                "dram.queueDelayHist::0-9 2\n"
                "dram.queueDelayHist::10-19 6\n"
                "dram.queueDelayHist::20-29 2\n",
                encoding="utf-8",
            )
            result = histogram_quantiles(path, "dram.queueDelayHist")
            self.assertEqual(result["samples"], 10)
            self.assertFalse(result["bucket_sample_mismatch"])
            self.assertEqual(result["p50"], 14.5)
            empty = histogram_quantiles(Path(directory) / "missing", "x")
            self.assertIsNone(empty["p50"])

    def test_histogram_accepts_scientific_notation_and_rejects_bad_quantile(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stats.txt"
            path.write_text("dram.totalLatencyHist::0-8.38861e+06 2\n"
                            "dram.totalLatencyHist::8.38861e+06-inf 2\n",
                            encoding="utf-8")
            result = histogram_quantiles(path, "dram.totalLatencyHist")
            self.assertEqual(result["samples"], 4)
            self.assertEqual(result["estimate_basis"], "Bucket Midpoint Estimate")
            self.assertEqual(result["p99"], 8.38861e+06)
            self.assertIsNone(result["declared_samples"])
            with self.assertRaises(ValueError):
                histogram_quantiles(path, "dram.totalLatencyHist", (0.0,))

    def test_diagnostics_are_rule_based_and_non_causal(self):
        stats = {
            "system.cpu.dcache.overallMisses::total": 2000,
            "system.cpu.dcache.prefetcher.pfIssued": 100,
            "system.cpu.dcache.prefetcher.pfUseful": 10,
            "system.cpu.dcache.prefetchFilledEvictions": 100,
            "system.cpu.dcache.prefetchUnusedEvictions": 20,
            "system.cpu.dcache.queueDelayHist::mean": 300,
            "system.cpu.dcache.serviceDelayHist::mean": 100,
        }
        names = {item["name"] for item in diagnose_metrics(stats)}
        self.assertIn("Cache Miss Pressure", names)
        self.assertIn("Prefetch Underutilization", names)
        self.assertIn("DRAM Queue Congestion", names)
        item = next(x for x in diagnose_metrics(stats)
                    if x["name"] == "Cache Miss Pressure")
        self.assertEqual(item["data_source"], "stats.txt")
        self.assertTrue(item["raw_fields"])

    def test_bank_requestor_skew_is_not_core_claim(self):
        stats = {"dram.bankRequestorAccesses::0": 1,
                 "dram.bankRequestorAccesses::1": 10}
        names = {item["name"] for item in diagnose_metrics(stats)}
        self.assertIn("Bank×Requestor Access Skew", names)
        self.assertNotIn("Requestor Resource Imbalance", names)

    def test_run_id_includes_effective_parameters_and_command(self):
        params = {"policy": "LRU", "prefetch": False, "maxinsts": 100}
        command = ["gem5.opt", "--maxinsts=100"]
        base = _experiment_run_id(Path.cwd(), params, command)
        self.assertNotEqual(base, _experiment_run_id(
            Path.cwd(), {**params, "prefetch": True}, command))
        self.assertNotEqual(base, _experiment_run_id(
            Path.cwd(), {**params, "maxinsts": 200}, command))
        self.assertNotEqual(base, _experiment_run_id(
            Path.cwd(), params, ["gem5.opt", "--maxinsts=200"]))

    def test_run_id_changes_when_git_source_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "audit@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "audit"], cwd=root, check=True)
            source = root / "workload.bin"
            source.write_bytes(b"one")
            subprocess.run(["git", "add", "workload.bin"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
            params = {"policy": "LRU"}
            command = ["workload.bin"]
            first = _experiment_run_id(root, params, command)
            source.write_bytes(b"two")
            second = _experiment_run_id(root, params, command)
            self.assertNotEqual(first, second)

    def test_source_identity_covers_staged_and_recursive_untracked_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "audit@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "audit"], cwd=root, check=True)
            tracked = root / "tracked.txt"
            tracked.write_text("base", encoding="utf-8")
            subprocess.run(["git", "add", "tracked.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
            tracked.write_text("staged", encoding="utf-8")
            nested = root / "new" / "nested.txt"
            nested.parent.mkdir()
            nested.write_text("untracked", encoding="utf-8")
            subprocess.run(["git", "add", "tracked.txt"], cwd=root, check=True)
            identity = _source_identity(root)
            self.assertTrue(identity["git_dirty"])
            self.assertTrue(identity["git_diff_sha256"])
            self.assertTrue(any(path.replace("\\", "/") == "new/nested.txt"
                                for path in identity["untracked_sha256"]))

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
