# Changelog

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

### Known limitations

- O3 Pipeline Stall Attribution is intentionally out of scope.
- DRAM percentile values are estimates from bounded histogram bucket midpoints.
- ReuseAwareRP is an engineering baseline, not a claim of universal speedup;
  negative workload results are retained.
