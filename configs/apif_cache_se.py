"""Minimal policy-selectable wrapper around the maintained SE configuration.

The wrapper patches the cache construction hook before se.py creates Root, so
replacement policies are configured as SimObjects rather than through the
deprecated post-configuration ``-P`` path.
"""
import argparse
import runpy
import sys

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument("--apif-policy", choices=("LRU", "BRRIP", "SHiP", "ReuseAwareRP"), default="LRU")
apif_args, remaining = parser.parse_known_args()
sys.argv = [sys.argv[0], *remaining]

from common import CacheConfig
from m5.objects import BRRIPRP, LRURP, ReuseAwareRP, SHiPPCRP

_original_config_cache = CacheConfig.config_cache

def _config_cache(args, system):
    _original_config_cache(args, system)
    policies = {
        "LRU": LRURP,
        "BRRIP": BRRIPRP,
        "SHiP": SHiPPCRP,
        "ReuseAwareRP": ReuseAwareRP,
    }
    policy = policies[apif_args.apif_policy]()
    for cpu in system.cpu:
        cpu.dcache.replacement_policy = policies[apif_args.apif_policy]()
        if getattr(cpu, "icache", None):
            cpu.icache.replacement_policy = policies[apif_args.apif_policy]()

CacheConfig.config_cache = _config_cache
runpy.run_path("configs/deprecated/example/se.py", run_name="__main__")
