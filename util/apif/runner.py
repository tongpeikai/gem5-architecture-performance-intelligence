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
import math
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
_HIST_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


def diagnose_metrics(stats: dict[str, float]) -> list[dict[str, Any]]:
    """Apply transparent, non-causal rules to one gem5 stats mapping."""
    diagnostics: list[dict[str, Any]] = []

    def add(name: str, observed: Any, rule: str, direction: str,
            fields: list[str], severity: str = "warning") -> None:
        diagnostics.append({"name": name, "severity": severity,
                            "observed": observed, "threshold": rule,
                            "rule": rule, "raw_fields": fields,
                            "data_source": "stats.txt", "next_check": direction})

    misses = next((v for k, v in stats.items()
                   if k.endswith("dcache.overallMisses::total")), None)
    if misses is not None and misses > 1000:
        add("Cache Miss Pressure", misses, "dcache misses > 1000",
            "Compare cache size, associativity, and workload locality.",
            [k for k in stats if k.endswith("dcache.overallMisses::total")])

    issued = next((v for k, v in stats.items() if k.endswith("pfIssued")), None)
    useful = next((v for k, v in stats.items() if k.endswith("pfUseful")), None)
    if issued and useful is not None and useful / issued < 0.25:
        add("Prefetch Underutilization", {"issued": issued, "useful": useful},
            "pfUseful / pfIssued < 0.25",
            "Check prefetch distance, cache capacity, and late/unused counts.",
            [k for k in stats if k.endswith("pfIssued") or k.endswith("pfUseful")])

    pf_evicted = next((v for k, v in stats.items()
                       if k.endswith("prefetchFilledEvictions")), None)
    pf_unused = next((v for k, v in stats.items()
                      if k.endswith("prefetchUnusedEvictions")), None)
    if pf_evicted and pf_unused is not None and pf_unused / pf_evicted > 0.10:
        add("Cache Eviction Pattern", {"prefetch_filled": pf_evicted,
                                        "prefetch_unused": pf_unused},
            "prefetchUnusedEvictions / prefetchFilledEvictions > 0.10",
            "Compare with prefetch-disabled paired execution; this is not a causal pollution claim.",
            [k for k in stats if k.endswith("prefetchFilledEvictions") or k.endswith("prefetchUnusedEvictions")])

    queue_mean = next((v for k, v in stats.items()
                       if k.endswith("queueDelayHist::mean")), None)
    service_mean = next((v for k, v in stats.items()
                         if k.endswith("serviceDelayHist::mean")), None)
    if queue_mean is not None and service_mean and queue_mean > 2 * service_mean:
        add("DRAM Queue Congestion", {"queue_mean": queue_mean,
                                       "service_mean": service_mean},
            "queue mean > 2 * service mean",
            "Inspect Bank×Requestor queue buckets and request mix.",
            [k for k in stats if k.endswith("queueDelayHist::mean") or k.endswith("serviceDelayHist::mean")])

    access_fields = [k for k in stats if "bankRequestorAccesses::" in k]
    access_counts = [stats[k] for k in access_fields if stats[k] > 0]
    if len(access_counts) >= 2 and max(access_counts) > 2 * min(access_counts):
        add("Bank×Requestor Access Skew", {
                "nonzero_cells": len(access_counts),
                "max_cell": max(access_counts),
                "min_nonzero_cell": min(access_counts)},
            "max nonzero Bank×Requestor cell > 2 * minimum",
            "Use explicit Bank/Requestor dimensions before making a core-level fairness claim.",
            access_fields)
    return diagnostics


def write_diagnostic_report(results: list[RunResult], output: Path) -> None:
    reports = [{"run_id": result.run_id, "status": result.status,
                "diagnostics": diagnose_metrics(result.stats)}
               for result in results]
    (output / "DIAGNOSTICS.json").write_text(
        json.dumps(reports, indent=2), encoding="utf-8")
    lines = ["# Integrated Diagnostics", "",
             "Rules are descriptive checks, not causal performance claims.", ""]
    for report in reports:
        lines.extend([f"## `{report['run_id']}` ({report['status']})", ""])
        if not report["diagnostics"]:
            lines.append("No rule thresholds triggered.")
        for item in report["diagnostics"]:
            lines.extend([f"- **{item['name']}**: observed `{item['observed']}`",
                          f"  - Severity: {item['severity']}",
                          f"  - Threshold: {item['threshold']}",
                          f"  - Rule: {item['rule']}",
                          f"  - Raw fields: {', '.join(item['raw_fields'])}",
                          f"  - Data source: {item['data_source']}",
                          f"  - Next check: {item['next_check']}"])
        lines.append("")
    (output / "DIAGNOSTICS.md").write_text("\n".join(lines), encoding="utf-8")


def histogram_quantiles(path: Path, prefix: str,
                        quantiles: tuple[float, ...] = (0.50, 0.95, 0.99)) -> dict[str, float | None]:
    """Estimate quantiles from gem5 Histogram output using bucket midpoints.

    The result is explicitly approximate: gem5 emits bounded buckets, not
    individual samples. Empty histograms return None for every quantile.
    """
    for quantile in quantiles:
        if not 0 < quantile <= 1:
            raise ValueError("quantiles must be greater than 0 and at most 1")
    buckets: list[tuple[float, float | None, float]] = []
    declared_samples: float | None = None
    pattern = re.compile(rf"{re.escape(prefix)}::({_HIST_NUMBER})-({_HIST_NUMBER}|inf)\s+({_HIST_NUMBER})")
    samples_pattern = re.compile(rf"{re.escape(prefix)}::samples\s+({_HIST_NUMBER})")
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        samples_match = samples_pattern.search(line)
        if samples_match:
            declared_samples = float(samples_match.group(1))
        match = pattern.search(line)
        if match:
            low_text, high_text, count_text = match.groups()
            high = None if high_text.lower() == "inf" else float(high_text)
            buckets.append((float(low_text), high, float(count_text)))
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
                result[name] = low if high is None else (low + high) / 2
                break
    result["samples"] = total
    result["declared_samples"] = declared_samples
    result["bucket_sample_mismatch"] = (
        declared_samples is not None and declared_samples != total)
    result["estimate_basis"] = "Bucket Midpoint Estimate"
    return result


def compute_fairness(shared_ipc: dict[str, float], solo_ipc: dict[str, float]) -> dict[str, Any]:
    """Compute paired multi-core metrics from shared and solo IPC values.

    Solo runs are the denominator for slowdown; missing or non-positive solo
    IPC is reported rather than silently converted into a numeric result.
    """
    cores = sorted(set(shared_ipc) & set(solo_ipc))
    missing = sorted((set(shared_ipc) | set(solo_ipc)) - set(cores))
    slowdown: dict[str, float | None] = {}
    invalid: list[str] = []
    invalid_values: dict[str, str] = {}
    shared: dict[str, float] = {}
    solo: dict[str, float] = {}
    for core in cores:
        try:
            current = float(shared_ipc[core])
            base = float(solo_ipc[core])
        except (TypeError, ValueError):
            invalid.append(core)
            invalid_values[core] = "non-numeric"
            continue
        if not math.isfinite(current) or not math.isfinite(base):
            invalid.append(core)
            invalid_values[core] = "non-finite"
            continue
        shared[core] = current
        solo[core] = base
        if base <= 0 or current < 0:
            invalid.append(core)
            invalid_values[core] = "solo_non_positive_or_shared_negative"
        else:
            value = base / current if current else None
            if value is not None and not math.isfinite(value):
                invalid.append(core)
                invalid_values[core] = "non-finite-slowdown"
            else:
                slowdown[core] = value
    valid = [c for c in cores if c not in invalid and c in slowdown]
    speedups = []
    finite_valid = []
    for core in valid:
        speedup = shared[core] / solo[core]
        if math.isfinite(speedup):
            speedups.append(speedup)
            finite_valid.append(core)
        else:
            invalid.append(core)
            invalid_values[core] = "non-finite-speedup"
    valid = finite_valid
    try:
        weighted = math.fsum(speedups) if speedups else None
    except (OverflowError, ValueError):
        weighted = None

    if speedups and all(value > 0 for value in speedups):
        minimum = min(speedups)
        try:
            reciprocal_sum = math.fsum(minimum / value for value in speedups)
            harmonic = (len(speedups) * minimum / reciprocal_sum
                        if reciprocal_sum and math.isfinite(reciprocal_sum)
                        else None)
        except (OverflowError, ValueError, ZeroDivisionError):
            harmonic = None
    else:
        harmonic = None

    shared_values = [shared[c] for c in valid]
    shared_scale = max((abs(value) for value in shared_values), default=0.0)
    if shared_scale:
        scaled_shared = [value / shared_scale for value in shared_values]
        try:
            scaled_total = math.fsum(scaled_shared)
            scaled_squares = math.fsum(value * value for value in scaled_shared)
            ipc_distribution = (scaled_total * scaled_total /
                                (len(scaled_shared) * scaled_squares)
                                if scaled_squares else None)
        except (OverflowError, ValueError, ZeroDivisionError):
            ipc_distribution = None
    else:
        ipc_distribution = None

    normalized = {}
    for core in valid:
        try:
            value = shared[core] / solo[core]
        except (OverflowError, ValueError, ZeroDivisionError):
            value = None
        if value is None or not math.isfinite(value):
            invalid.append(core)
            invalid_values[core] = "non-finite-normalized-ipc"
        else:
            normalized[core] = value
    valid = [core for core in valid if core in normalized]
    normalized_values = list(normalized.values())
    normalized_scale = max((abs(value) for value in normalized_values), default=0.0)
    if normalized_scale:
        scaled_normalized = [value / normalized_scale for value in normalized_values]
        try:
            norm_total = math.fsum(scaled_normalized)
            norm_squares = math.fsum(value * value for value in scaled_normalized)
            normalized_jain = (norm_total * norm_total /
                               (len(scaled_normalized) * norm_squares)
                               if norm_squares else None)
        except (OverflowError, ValueError, ZeroDivisionError):
            normalized_jain = None
    else:
        normalized_jain = None
    for name, value in (("weighted_speedup", weighted),
                        ("harmonic_speedup", harmonic),
                        ("ipc_distribution_fairness", ipc_distribution),
                        ("jain_fairness", normalized_jain)):
        if value is not None and not math.isfinite(value):
            if name == "weighted_speedup":
                weighted = None
            elif name == "harmonic_speedup":
                harmonic = None
            elif name == "ipc_distribution_fairness":
                ipc_distribution = None
            else:
                normalized_jain = None
    return {"cores": valid, "slowdown": slowdown, "weighted_speedup": weighted,
            "harmonic_speedup": harmonic,
            "ipc_distribution_fairness": ipc_distribution,
            "jain_fairness": normalized_jain,
            "normalized_ipc": normalized,
            "missing_cores": missing, "invalid_cores": invalid,
            "invalid_values": invalid_values}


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
            value = float(fields[1])
            if math.isfinite(value):
                values[fields[0]] = value
        except ValueError:
            continue
    missing = [name for name in REQUIRED_STATS if name not in values]
    if "simTicks" in values and "simInsts" in values and values["simInsts"]:
        values["derived.ipc_proxy"] = values["simInsts"] / values["simTicks"]
    return values, missing


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_identity(root: Path) -> dict[str, Any]:
    try:
        subprocess.check_output(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=root, text=True, stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        return {"git_commit": None, "git_dirty": False,
                "git_diff_sha256": None, "untracked_sha256": {}}
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
        status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)
        diff = subprocess.check_output(["git", "diff", "HEAD", "--binary"], cwd=root)
        untracked = {}
        for line in status.splitlines():
            if line.startswith("?? "):
                path = root / line[3:]
                if path.is_file():
                    untracked[str(path.relative_to(root))] = _sha256(path)
                elif path.is_dir():
                    for child in sorted(path.rglob("*")):
                        if child.is_file():
                            untracked[str(child.relative_to(root))] = _sha256(child)
        diff_hash = hashlib.sha256(diff).hexdigest()
    except OSError:
        raise
    return {"git_commit": commit, "git_dirty": bool(status),
            "git_diff_sha256": diff_hash, "untracked_sha256": untracked}


def _input_hashes(root: Path, command: list[str]) -> dict[str, str]:
    hashes = {}
    for arg in command:
        if "{" in arg:
            continue
        candidate = Path(arg)
        if not candidate.is_absolute():
            candidate = root / candidate
        if candidate.is_file():
            key = str(candidate.relative_to(root)) if candidate.is_relative_to(root) else str(candidate)
            hashes[key] = _sha256(candidate)
    return hashes


def _experiment_run_id(root: Path, params: dict[str, Any],
                       command: list[str]) -> str:
    identity = _source_identity(root)
    identity["input_sha256"] = _input_hashes(root, command)
    run_key = {"parameters": params, "command": command, "source": identity}
    return hashlib.sha256(_stable_json(run_key).encode()).hexdigest()[:12]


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
    environment = {"python": sys.version, "platform": platform.platform()}
    results: list[RunResult] = []
    defaults = spec.get("parameters", {})
    for params in _expand(spec):
        params = {**defaults, **params}
        template = [str(arg).format(**{**params, "run_dir": "{run_dir}"}) for arg in command]
        run_id = _experiment_run_id(root, params, template)
        identity = _source_identity(root)
        identity["input_sha256"] = _input_hashes(root, template)
        run_dir = output / run_id
        result_file = run_dir / "result.json"
        expected_command = [str(arg).format(**{**params, "run_dir": str(run_dir)})
                            for arg in command]
        if resume and result_file.exists():
            try:
                cached = json.loads(result_file.read_text())
                metadata = json.loads((run_dir / "metadata.json").read_text())
                if (cached.get("status") == "PASS" and
                        metadata.get("parameters") == params and
                        metadata.get("command") == expected_command and
                        metadata.get("source") == identity):
                    results.append(RunResult(**cached))
                    continue
            except (OSError, TypeError, ValueError, json.JSONDecodeError):
                pass
        if not resume or result_file.exists():
            for stale in ("result.json", "stats.txt", "config.ini", "config.json"):
                (run_dir / stale).unlink(missing_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)
        render_params = {**params, "run_dir": str(run_dir)}
        rendered = [str(arg).format(**render_params) for arg in command]
        (run_dir / "command.json").write_text(json.dumps(rendered, indent=2), encoding="utf-8")
        (run_dir / "metadata.json").write_text(
            json.dumps({"parameters": params, "command": rendered,
                        "source": identity, "environment": environment}, indent=2),
            encoding="utf-8",
        )
        start = time.time()
        with (run_dir / "stdout.log").open("w", encoding="utf-8") as stdout, (run_dir / "stderr.log").open("w", encoding="utf-8") as stderr:
            completed = subprocess.run(rendered, cwd=root, stdout=stdout, stderr=stderr, text=True)
        stats, missing = _parse_stats(run_dir / "stats.txt")
        histogram_mismatch = False
        for prefix in ("queueDelayHist", "serviceDelayHist", "totalLatencyHist"):
            histogram = histogram_quantiles(run_dir / "stats.txt", prefix)
            histogram_mismatch |= bool(histogram.get("bucket_sample_mismatch"))
            for key, value in histogram.items():
                if isinstance(value, (int, float)):
                    stats[f"derived.{prefix}.{key}"] = float(value)
        status = ("PASS" if completed.returncode == 0 and not missing and
                  not histogram_mismatch else "FAIL")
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
    lines.extend(["", "## DRAM latency percentiles", "",
                  "Values are **Bucket Midpoint Estimates** from bounded gem5 histograms.",
                  "", "| Run | Histogram | Samples | P50 | P95 | P99 |", "|---|---|---:|---:|---:|---:|"])
    for result in results:
        for prefix in ("queueDelayHist", "serviceDelayHist", "totalLatencyHist"):
            values = {key.rsplit(".", 1)[-1]: value for key, value in result.stats.items()
                      if key.startswith(f"derived.{prefix}.")}
            if values:
                lines.append(f"| `{result.run_id}` | {prefix} | {values.get('samples', '')} | "
                             f"{values.get('p50', '')} | {values.get('p95', '')} | {values.get('p99', '')} |")
    (output / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("spec", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--no-resume", "--force", action="store_true")
    args = parser.parse_args(argv)
    results = run(args.spec, args.root, args.output, not args.no_resume)
    write_report(results, args.output)
    write_diagnostic_report(results, args.output)
    return 0 if all(result.status == "PASS" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
