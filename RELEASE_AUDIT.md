# Release Audit

Status: v1.0.3 final maintenance release audit.

The authoritative commit and tree are recorded in Git history. Release tags
are created only after targeted tests and documentation checks pass.

## Scope and source integrity

- The repository is a gem5 26.0.0.0-based tree with local APIF extensions.
- The project remote is the public repository
  `tongpeikai/gem5-architecture-performance-intelligence`. The exact imported
  upstream commit is not asserted because it was not independently confirmed;
  no upstream commit was fabricated.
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
| RISC-V `gem5.opt` build | PASS, clean WSL2 acceptance evidence from v1.0.0; not rerun in v1.0.2 |
| CacheBlk lifecycle GTest | PASS, 3/3 in the clean WSL2 acceptance run for v1.0.0; not rerun in this Python-only maintenance release |
| ReuseAwareRP GTest | PASS, 3/3 in the clean WSL2 acceptance run for v1.0.0; not rerun in this Python-only maintenance release |
| Python runner tests | PASS, 16/16 in the v1.0.3 local run; APIF CI is the release gate |
| Real prefetch/eviction artifacts | PASS; unused eviction reconciles with `pfUnused` |
| Real DRAM histogram artifact | PASS; empty samples are represented explicitly |
| Real multicore fairness artifact | PASS; solo/shared pairing retained |
| End-to-end demo | PASS; one RISC-V run produced stats, report and diagnostics |
| Cache invalidation attribution fix | PASS in source review; replacement path is explicit and non-replacement invalidations have a separate counter |
| CacheBlk move lifecycle fix | PASS, compiled 3/3 in the clean WSL2 acceptance run; not changed in v1.0.2 |
| Run identity hardening | PASS, covered by runner tests |
| Scientific-notation histogram regression | PASS, covered by runner tests and real 54,046-sample stats |
| Bank×Requestor diagnostic naming | PASS, no core-level claim without mapping |
| Clean WSL2 RISC-V rebuild | PASS; recorded in release evidence |
| Full gem5 unit-test suite | NOT RUN (out of scope) |
| ALL-ISA build | NOT RUN (out of scope) |
| GitHub push/release | PASS for v1.0.2; v1.0.3 is created only after this audit and APIF CI succeed |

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
