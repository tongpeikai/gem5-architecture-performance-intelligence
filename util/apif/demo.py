"""One-command representative end-to-end APIF demonstration."""
from __future__ import annotations

import argparse
from pathlib import Path

from util.apif.runner import run, write_diagnostic_report, write_report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--gem5", type=Path, default=Path("build/RISCV/gem5.opt"))
    parser.add_argument("--policy", default="ReuseAwareRP",
                        choices=("LRU", "BRRIP", "SHiP", "ReuseAwareRP"))
    parser.add_argument("--mode", type=int, default=0, choices=range(5))
    parser.add_argument("--prefetch", action="store_true")
    parser.add_argument("--maxinsts", type=int, default=300000)
    parser.add_argument("--force", "--no-resume", action="store_true",
                        help="ignore cached successful results and rerun")
    args = parser.parse_args()
    gem5 = args.gem5 if args.gem5.is_absolute() else args.root / args.gem5
    command = [str(gem5), "--outdir={run_dir}", "configs/apif_cache_se.py",
               "--apif-policy={policy}", "-c",
               "util/apif/benchmarks/microbench", "-o", "{mode}",
               "--cpu-type=TimingSimpleCPU", "--caches", "--l2cache",
               "--l1d_size=2kB", "--l1d_assoc=2", "--l2_size=8kB",
               "--l2_assoc=2", "--mem-size=64MB", "--maxinsts={maxinsts}"]
    if args.prefetch:
        command.append("--l1d-hwp-type=StridePrefetcher")
    spec = {"command": command,
            "parameters": {"prefetch": args.prefetch,
                           "maxinsts": args.maxinsts},
            "matrix": {"policy": [args.policy], "mode": [args.mode]}}
    results = run(spec_path=_write_ephemeral_spec(spec, args.output),
                  root=args.root, output=args.output, resume=not args.force)
    write_report(results, args.output)
    write_diagnostic_report(results, args.output)
    return 0 if all(item.status == "PASS" for item in results) else 1


def _write_ephemeral_spec(spec: dict, output: Path) -> Path:
    import json
    output.mkdir(parents=True, exist_ok=True)
    path = output / ".demo-spec.json"
    path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    raise SystemExit(main())
