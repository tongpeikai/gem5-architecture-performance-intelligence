# Independent Code Review Notes

## Cache invalidation attribution

`BaseCache::invalidateBlock` now receives an explicit replacement flag. The
`Cache::evictBlock` replacement path passes `true`; flush, coherence, clusivity,
and packet invalidation paths retain the default `false`. Replacement-only
prefetch/demand/reuse counters are therefore not incremented by generic
invalidation. `nonReplacementInvalidations` records the separate valid-block
invalidation class.

## CacheBlk lifecycle

`CacheBlk::operator=(CacheBlk&&)` copies prefetch source, filled state, demand
use count, and fill tick directly. It does not call `setPrefetched`, so a
demand-used prefetch cannot become unused during movement. The moved-from block
is invalidated by the existing lifecycle path.

## Experiment identity

The runner hashes effective parameters, the rendered command template, Git
commit and `git diff HEAD --binary` (covering staged and unstaged changes),
recursive relevant untracked files, and existing command input files. Resume
also verifies metadata and PASS status. The demo includes prefetch and
`maxinsts` in effective parameters and passes `--force`/`--no-resume` through
to the runner.

## Histogram and diagnostics

`compute_fairness` uses solo IPC as the slowdown denominator. Raw shared IPC
is reported as `IPC Distribution Fairness`; normalized Shared IPC / Solo IPC
is reported as `Jain Fairness Index`. Missing, zero, negative, and non-finite
inputs are not silently converted into a score. Aggregation uses scaled values
and `math.fsum`; overflow-prone totals and unstable ratios return `None`, while
normal finite inputs retain the original metric definitions.

Histogram parsing accepts decimal and scientific-notation boundaries, checks
quantile bounds, preserves empty samples, and exposes P50/P95/P99 as bounded
bucket-midpoint estimates in `results.json` and `REPORT.md`. Bank×Requestor
skew is named independently; no core-level imbalance claim is emitted without
an explicit mapping.

## Evidence boundary

The clean WSL2 RISC-V build and compiled C++ GTests are historical acceptance
evidence from the v1.0.0 release (`gem5.opt`, CacheBlk 3/3, ReuseAwareRP 3/3).
This v1.0.3 maintenance release changes only Python, documentation, and CI;
it intentionally does not repeat the C++ build. The current release evidence
is the 16/16 Python runner test run, syntax check, diff check, and APIF CI.
