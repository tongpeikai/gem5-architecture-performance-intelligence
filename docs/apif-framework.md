# gem5 Architecture Simulation & Performance Intelligence Framework

This project is an engineering extension of gem5 26.0.0.0. It keeps the
upstream simulator behavior as the baseline and adds six independently
testable capabilities.

## Architecture

```mermaid
flowchart TD
  B[Static RISC-V microbenchmarks] --> C[Classic Cache]
  C --> P[Prefetch lifecycle probes]
  C --> R[ReuseAwareRP]
  C --> M[Memory controller]
  M --> D[Bank x Requestor diagnostics]
  S[gem5 stats.txt] --> E[util/apif runner]
  E --> F[CSV JSON Markdown reports]
  E --> Q[Paired multi-core fairness metrics]
```

## Six contributions

1. `util/apif/runner.py` records command, source identity, environment, logs,
   strict required statistics, resume state, and machine-readable reports.
2. `src/mem/cache/` records prefetch fill tick, useful lead ticks, and unused
   residence ticks. A zero-sample result remains zero/`nan`.
3. `src/mem/cache/replacement_policies/reuse_aware_rp.*` implements a bounded
   local reuse score. Prefetch insertions start cold; demand touches raise the
   score; victim selection is deterministic.
4. `compute_fairness` uses solo IPC as the slowdown denominator and reports
   missing/invalid cores instead of silently filling values.
5. `src/mem/dram_interface.*` adds bounded Bank×Requestor vectors and 32-bucket
   queue/service/total latency histograms without changing DRAM scheduling.
6. `BaseCache::invalidateBlock` and CacheBlk lifecycle metadata provide
   **Cache Eviction Attribution & Demand-Reuse Tracking**, distinguishing
   replacement from other invalidations and preserving demand-use state.
   The runner combines these cache, prefetch, DRAM, and requestor fields into
   diagnostics.

## Integrated diagnostics

`diagnose_metrics` and `write_diagnostic_report` in `util/apif/runner.py`
produce `DIAGNOSTICS.json` and `DIAGNOSTICS.md`. The checks report raw values,
the threshold rule, and a next investigation direction for cache miss pressure,
prefetch underutilization, prefetch-filled eviction patterns, DRAM queue
congestion, and Bank×Requestor imbalance.

The rules are descriptive and deliberately do not claim causal pollution or
interference. Reports can be generated from collected `stats.txt` files without
changing the simulation.

For a compact end-to-end demonstration using the existing RISC-V build:

```bash
PYTHONPATH=. python util/apif/demo.py --output artifacts/end-to-end-demo \
  --policy ReuseAwareRP --mode 0 --prefetch
```

The command records the run identity, command, configuration, logs, `stats.txt`,
parsed results, and the integrated diagnostic report.

## Reproduce

From the repository root in WSL2:

```bash
make -C util/apif/benchmarks CC=riscv64-linux-gnu-gcc
scons -j4 build/RISCV/gem5.opt
build/RISCV/gem5.opt --outdir=artifacts/policy-sweep/LRU/m0 \
  configs/apif_cache_se.py --apif-policy=LRU \
  -c util/apif/benchmarks/microbench -o 0 \
  --cpu-type=TimingSimpleCPU --caches --l2cache \
  --l1d_size=2kB --l1d_assoc=2 --l2_size=8kB --l2_assoc=2 \
  --mem-size=64MB --maxinsts=300000
```

The benchmark modes are `0` sequential, `1` stride, `2` hotset, `3` random,
`4` hotset-plus-streaming, `5` compute, `6` memory, `7` branch, and `8`
dependency chain.

Run Python tests with:

```bash
PYTHONPATH=. python -m unittest discover -s util/apif/tests -v
```

## Evidence

Existing real results are retained under the WSL2 artifacts directory:

- `artifacts/microbench-timing/` — prefetch off/on pairs
- `artifacts/policy-sweep/` — four-policy, five-workload comparison
- `artifacts/multicore/` — solo/shared fairness experiment
- `artifacts/dram-hist/` — LinearGenerator and RandomGenerator histograms

These artifacts are local evidence and are not required source dependencies.

## Scope and limitations

The project does not include O3 stall attribution, ALL-ISA builds, large
benchmarks, model training, or claims of causal pollution attribution. The
DRAM P50/P95/P99 values are bucket-midpoint estimates, not exact per-request
percentiles.
