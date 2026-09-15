"""
bench_provenance.py
Shared provenance header for the Cognitive Labot benchmark harnesses.

Every benchmark prints the host CPU it actually ran on and a SHA-256 prefix of
each module whose behaviour it measures. Two failure modes motivate this:

  1. Attributing a timing to the wrong machine. A number measured on a
     development PC and reported as deployment-host performance is a factual
     error a reviewer can catch and an author cannot easily disprove.
  2. Benchmarking a stale or edited copy of a module. If a harness is moved to
     another machine alongside vendored copies of its dependencies, nothing
     otherwise guarantees those copies match the ones in the paper's repository.

Printing both facts alongside the results makes each run self-describing, so a
pasted console log is sufficient evidence of what was measured and where.
"""

import hashlib
import os
import platform
import sys


def detect_hardware() -> str:
    """The actual host CPU, read from /proc/cpuinfo on Linux (which is what
    identifies a Raspberry Pi model) and from the platform module elsewhere."""
    model = ""
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if line.startswith("Model"):
                    model = line.split(":", 1)[1].strip()
                    break
            if not model:
                f.seek(0)
                for line in f:
                    if line.startswith("model name"):
                        model = line.split(":", 1)[1].strip()
                        break
    except Exception:
        pass
    if not model:
        model = platform.processor() or platform.machine() or "unknown"
    return (f"{model} ({platform.system()} {platform.release()}, "
            f"{platform.python_implementation()} {platform.python_version()})")


def module_digest(module_name: str) -> str:
    """SHA-256 prefix of the source file backing an imported module."""
    mod = sys.modules.get(module_name)
    path = getattr(mod, "__file__", None) if mod else None
    if not path:
        path = os.path.join(os.path.dirname(os.path.realpath(__file__)),
                            module_name + ".py")
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]
    except Exception:
        return "unavailable"


def print_header(title: str, subtitle: str = "", measured_modules=()):
    width = 84
    print("\n" + "=" * width)
    print(f" [BENCHMARK] {title}")
    if subtitle:
        print(f" {subtitle}")
    print(f" Host: {detect_hardware()}")
    for name in measured_modules:
        print(f" Measured module: {name}.py  sha256:{module_digest(name)}")
    print("=" * width + "\n")
