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
commit/dirty diff, relevant untracked files, and existing command input files.
The demo includes prefetch and `maxinsts` in effective parameters. `--force` is
an alias for `--no-resume`.

## Histogram and diagnostics

Histogram parsing accepts decimal and scientific-notation boundaries, checks
quantile bounds, preserves empty samples, and exposes P50/P95/P99 as bounded
bucket-midpoint estimates in `results.json` and `REPORT.md`. Bank×Requestor
skew is named independently; no core-level imbalance claim is emitted without
an explicit mapping.

## Evidence boundary

Python tests and real historical stats parsing pass. A fresh RISC-V build and
compiled C++ GTests in the clean WSL2 clone are BLOCKED because SCons and gtest
headers are unavailable there; the old dirty WSL2 binary was not reused as
fresh-build evidence.
