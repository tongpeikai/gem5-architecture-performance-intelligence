# Changelog

## v1.0.3 - Final maintenance release

- Made fairness aggregation numerically stable for extreme IPC values,
  overflow-prone sums, tiny denominators, and non-finite inputs.
- Suppressed expected Git lookup noise for non-Git temporary test roots while
  preserving real Git command failures.
- Added extreme-value regression coverage and refreshed final audit wording.

## v1.0.2 - Maintenance release

- Hardened `compute_fairness` with float conversion, finite-value validation,
  explicit invalid-core reporting, and well-defined shared/solo zero handling.
- Added regression coverage for NaN/Inf, zero IPC, resume, metadata mismatch,
  failed-result reruns, and force reruns.
- Upgraded the project CI actions and corrected release audit evidence wording.

## v1.0.1 - Maintenance release

- Hardened runner source identity, recursive untracked-file hashing, resume
  validation, force reruns, finite-stat handling, and histogram sample checks.
- Distinguished raw IPC Distribution Fairness from normalized Jain fairness.
- Corrected six-contribution documentation and release audit status.
- Added a lightweight project-specific GitHub Actions workflow.

## Architecture Simulation & Performance Intelligence Framework

### Current snapshot

- Added `util/apif/runner.py` for reproducible JSON/YAML experiment matrices,
  metadata capture, strict stats validation, resume, and reports.
- Added prefetch fill-lead and unused-residence accounting in the classic cache
  path without changing prefetch scheduling.
- Added configurable `ReuseAwareRP`, with demand/prefetch-aware insertion and
  deterministic local reuse scoring.
- Added bounded DRAM Bank×Requestor latency attribution and queue/service/total
  latency histograms.
- Added a static RISC-V microbenchmark covering sequential, stride, hotset,
  random, mixed, compute, branch, and dependency workloads.
- Added a policy-selectable RISC-V SE configuration for LRU, BRRIP, SHiP, and
  ReuseAwareRP comparisons.
- Added Cache Block source/reuse metadata and valid-block eviction attribution,
  including demand-filled, prefetch-used, prefetch-unused, and reused counts.
- Added rule-based integrated diagnostics to the experiment runner, with raw
  values and explicit non-causal recommendations.

### Known limitations

- O3 Pipeline Stall Attribution is intentionally out of scope.
- DRAM percentile values are estimates from bounded histogram bucket midpoints.
- ReuseAwareRP is an engineering baseline, not a claim of universal speedup;
  negative workload results are retained.
