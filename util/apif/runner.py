"""Small, reproducible experiment runner for gem5 research sweeps.

The runner intentionally uses only the Python standard library for execution,
recording and reporting. YAML input is supported when PyYAML is already
installed; JSON is always available.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import os
import platform
import shlex
import subprocess
import sys
import time
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REQUIRED_STATS = ("simTicks", "simInsts")


def histogram_quantiles(path: Path, prefix: str,
                        quantiles: tuple[float, ...] = (0.50, 0.95, 0.99)) -> dict[str, float | None]:
    """Estimate quantiles from gem5 Histogram output using bucket midpoints.

    The result is explicitly approximate: gem5 emits bounded buckets, not
    individual samples. Empty histograms return None for every quantile.
    """
    buckets: list[tuple[int, int, int]] = []
    pattern = re.compile(rf"{re.escape(prefix)}::(\d+)-(\d+)\s+(\d+)")
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        match = pattern.search(line)
        if match:
            buckets.append(tuple(int(value) for value in match.groups()))
    total = sum(count for _, _, count in buckets)
    result: dict[str, float | None] = {}
    for quantile in quantiles:
        name = f"p{int(quantile * 100)}"
        if not total:
            result[name] = None
            continue
        cumulative = 0
        result[name] = None
        for low, high, count in buckets:
            cumulative += count
            if cumulative / total >= quantile:
                result[name] = (low + high) / 2
                break
    result["samples"] = total
    return result


def compute_fairness(shared_ipc: dict[str, float], solo_ipc: dict[str, float]) -> dict[str, Any]:
    """Compute paired multi-core metrics from shared and solo IPC values.

    Solo runs are the denominator for slowdown; missing or non-positive solo
    IPC is reported rather than silently converted into a numeric result.
    """
    cores = sorted(set(shared_ipc) & set(solo_ipc))
    missing = sorted((set(shared_ipc) | set(solo_ipc)) - set(cores))
    slowdown = {}
    invalid = []
    for core in cores:
        base = float(solo_ipc[core])
        current = float(shared_ipc[core])
        if base <= 0 or current < 0:
            invalid.append(core)
        else:
            slowdown[core] = base / current if current else None
    valid = [c for c in cores if c not in invalid and slowdown[c] is not None]
    speedups = [shared_ipc[c] / solo_ipc[c] for c in valid]
    weighted = sum(speedups) if speedups else None
    harmonic = len(speedups) / sum(1 / x for x in speedups) if speedups and all(speedups) else None
    total = sum(shared_ipc[c] for c in valid)
    squares = sum(shared_ipc[c] ** 2 for c in valid)
    jain = total * total / (len(valid) * squares) if valid and squares else None
    return {"cores": valid, "slowdown": slowdown, "weighted_speedup": weighted,
            "harmonic_speedup": harmonic, "jain_fairness": jain,
            "missing_cores": missing, "invalid_cores": invalid}


def _load_spec(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    try:
        import yaml  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "YAML input requires an already-installed PyYAML; use JSON "
            "or install PyYAML explicitly."
        ) from exc
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("experiment specification must be a mapping")
    return data


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _expand(spec: dict[str, Any]) -> list[dict[str, Any]]:
    matrix = spec.get("matrix", {})
    if not isinstance(matrix, dict):
        raise ValueError("matrix must be a mapping")
    keys = list(matrix)
    values = []
    for key in keys:
        choice = matrix[key]
        if not isinstance(choice, list) or not choice:
            raise ValueError(f"matrix entry {key!r} must be a non-empty list")
        values.append(choice)
    runs = []
    for combination in itertools.product(*values) if values else [()]:
        params = dict(zip(keys, combination))
        runs.append(params)
    return runs


def _parse_stats(path: Path) -> tuple[dict[str, float], list[str]]:
    values: dict[str, float] = {}
    if not path.exists():
        return {}, list(REQUIRED_STATS)
    for line in path.read_text(errors="replace").splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[0].startswith("-"):
            continue
        try:
            values[fields[0]] = float(fields[1])
        except ValueError:
            continue
    missing = [name for name in REQUIRED_STATS if name not in values]
    if "simTicks" in values and "simInsts" in values and values["simInsts"]:
        values["derived.ipc_proxy"] = values["simInsts"] / values["simTicks"]
    return values, missing


def _source_identity(root: Path) -> dict[str, Any]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    return {"git_commit": commit, "git_dirty": dirty}


@dataclass
class RunResult:
    run_id: str
    status: str
    parameters: dict[str, Any]
    returncode: int | None
    stats: dict[str, float]
    missing_stats: list[str]
    directory: str

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def run(spec_path: Path, root: Path, output: Path, resume: bool = True) -> list[RunResult]:
    spec = _load_spec(spec_path)
    command = spec.get("command")
    if not isinstance(command, list) or not command:
        raise ValueError("command must be a non-empty argv list")
    output.mkdir(parents=True, exist_ok=True)
    identity = _source_identity(root)
    environment = {"python": sys.version, "platform": platform.platform()}
    results: list[RunResult] = []
    for params in _expand(spec):
        run_id = hashlib.sha256(_stable_json(params).encode()).hexdigest()[:12]
        run_dir = output / run_id
        result_file = run_dir / "result.json"
        if resume and result_file.exists():
            results.append(RunResult(**json.loads(result_file.read_text())))
            continue
        run_dir.mkdir(parents=True, exist_ok=True)
        rendered = [str(arg).format(**params) for arg in command]
        (run_dir / "command.json").write_text(json.dumps(rendered, indent=2), encoding="utf-8")
        (run_dir / "metadata.json").write_text(
            json.dumps({"parameters": params, "source": identity, "environment": environment}, indent=2),
            encoding="utf-8",
        )
        start = time.time()
        with (run_dir / "stdout.log").open("w", encoding="utf-8") as stdout, (run_dir / "stderr.log").open("w", encoding="utf-8") as stderr:
            completed = subprocess.run(rendered, cwd=root, stdout=stdout, stderr=stderr, text=True)
        stats, missing = _parse_stats(run_dir / "stats.txt")
        status = "PASS" if completed.returncode == 0 and not missing else "FAIL"
        result = RunResult(run_id, status, params, completed.returncode, stats, missing, str(run_dir))
        result_file.write_text(json.dumps(result.as_dict(), indent=2), encoding="utf-8")
        (run_dir / "timing.json").write_text(json.dumps({"seconds": time.time() - start}, indent=2), encoding="utf-8")
        results.append(result)
    return results


def write_report(results: list[RunResult], output: Path) -> None:
    rows = [result.as_dict() for result in results]
    (output / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    keys = sorted({key for result in results for key in result.stats})
    with (output / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["run_id", "status", "returncode", *keys])
        writer.writeheader()
        for result in results:
            writer.writerow({"run_id": result.run_id, "status": result.status, "returncode": result.returncode, **result.stats})
    lines = ["# Experiment Report", "", "| Run | Status | Missing fields |", "|---|---|---|"]
    lines.extend(f"| `{r.run_id}` | {r.status} | {', '.join(r.missing_stats) or 'none'} |" for r in results)
    (output / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("spec", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args(argv)
    results = run(args.spec, args.root, args.output, not args.no_resume)
    write_report(results, args.output)
    return 0 if all(result.status == "PASS" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
