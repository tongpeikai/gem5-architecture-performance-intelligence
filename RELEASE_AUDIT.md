# Release Audit

Status: final independent-audit fixes applied; public release and GitHub push were not performed.

The authoritative commit and tree are recorded in the accompanying Git audit
material; this document intentionally avoids duplicating a mutable hash.

## Scope and source integrity

- The repository is a gem5 26.0.0.0-based tree with local APIF extensions.
- No Git remote is configured, so an upstream URL and canonical upstream commit are not asserted. The local history keeps the imported snapshot and subsequent project commits; no upstream commit was fabricated.
- `LICENSE`, `COPYING`, the original gem5 README content, and source copyright headers remain present.
- No third-party dataset or generated benchmark binary is required by the checked-in runner.

## Six contribution status

| Contribution | Status | Evidence |
|---|---|---|
| Reproducible experiment runner | PASS | `util/apif/runner.py`, Python tests, per-run metadata and reports |
| Prefetch lifecycle analysis | PASS | Cache lifecycle counters and real paired artifacts |
| ReuseAwareRP | PASS | C++ policy and GTest; real policy sweep artifacts |
| Multicore resource/fairness analysis | PASS | Paired solo/shared artifacts and derived metrics |
| DRAM Bank×Requestor diagnostics | PASS | Cross-dimension vectors and bounded histograms |
| Cache eviction attribution | PASS | CacheBlk lifecycle metadata and real eviction reconciliation |

## Quality gate

| Check | Result |
|---|---|
| RISC-V `gem5.opt` build | PASS (existing incremental build) |
| ReuseAwareRP GTest | PASS, 3/3 |
| CacheBlk lifecycle GTest | PASS, 1/1 |
| Python runner tests | PASS, 11/11 |
| Real prefetch/eviction artifacts | PASS; unused eviction reconciles with `pfUnused` |
| Real DRAM histogram artifact | PASS; empty samples are represented explicitly |
| Real multicore fairness artifact | PASS; solo/shared pairing retained |
| End-to-end demo | PASS; one RISC-V run produced stats, report and diagnostics |
| Cache invalidation attribution fix | PASS in source review; replacement path is explicit and non-replacement invalidations have a separate counter |
| CacheBlk move lifecycle fix | PASS in source review and Python-independent test source; compiled GTest requires the unavailable clean-build dependencies |
| Run identity hardening | PASS, covered by runner tests |
| Scientific-notation histogram regression | PASS, covered by runner tests and real 54,046-sample stats |
| Bank×Requestor diagnostic naming | PASS, no core-level claim without mapping |
| Clean WSL2 RISC-V rebuild | BLOCKED; `scons`/`SCons` unavailable and sudo requires a password |
| Full gem5 unit-test suite | NOT RUN (out of scope) |
| ALL-ISA build | NOT RUN (out of scope) |
| GitHub push/release | NOT RUN (explicitly deferred) |

## Reproducibility and known limits

The end-to-end demo is driven by `util/apif/demo.py` and writes a self-contained
run directory under `artifacts/end-to-end-demo/`. Diagnostics are rule-based
observations sourced from `stats.txt`; they do not establish causal pollution,
contention, or slowdown. DRAM percentiles are bounded histogram bucket-midpoint
estimates rather than exact per-request quantiles. The project does not claim
that ReuseAwareRP wins every workload; negative comparison results are retained
in the policy-sweep artifacts.

No absolute workstation path is required by the documented commands. Generated
artifacts and local build products should be reviewed before any public push.
