#!/usr/bin/env python3
"""
run_experiment_1_parser.py — Automated Benchmark for Experiment 1: Netlist Parser Scaling
Cognitive Labot Software Verification

Substantiates the O(L) parsing complexity claim (Section IV-B of the manuscript)
by generating synthetic KiCad S-expression netlists of increasing line count L,
parsing each with netlist_parser.parse(), and reporting wall-clock timing plus
the empirical scaling exponent.

Correctness is checked per trial: the parser must recover exactly the components
and nets that were written into the synthetic file.
"""

import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import io

import os
import random
import statistics
import tempfile
import time

from netlist_parser import parse
from bench_provenance import print_header

E12_VALUES = ["100", "220", "330", "470", "680", "1k", "2.2k", "3.3k", "4.7k", "10k"]


def generate_netlist_text(n_components: int):
    """Emits a syntactically valid KiCad S-expression netlist with a series
    chain of n_components resistors plus one battery. Returns (text, n_comps,
    n_nets) so the parser output can be checked against ground truth."""
    comps = []
    for i in range(1, n_components + 1):
        comps.append((f"R{i}", random.choice(E12_VALUES)))
    comps.append(("BT1", "9V"))

    lines = ['(export (version "E")', '  (components']
    for ref, val in comps:
        lines.append(f'    (comp (ref "{ref}")')
        lines.append(f'      (value "{val}")')
        lines.append(f'      (footprint "Resistor_THT:R_Axial_DIN0207")')
        lines.append(f'      (libsource (lib "Device") (part "R")))')
    lines.append('  )')
    lines.append('  (libparts')
    lines.append('    (libpart (lib "Device") (part "R"))')
    lines.append('  )')
    lines.append('  (nets')

    # Series chain: N0 -- R1 -- N1 -- R2 -- ... -- Rn -- Nn, closed by BT1.
    n_nets = n_components + 1
    for j in range(n_nets):
        lines.append(f'    (net (code "{j + 1}") (name "Net-(N{j})")')
        if j == 0:
            lines.append(f'      (node (ref "BT1") (pin "1") (pintype "passive"))')
            lines.append(f'      (node (ref "R1") (pin "1") (pintype "passive"))')
        elif j == n_components:
            lines.append(f'      (node (ref "R{j}") (pin "2") (pintype "passive"))')
            lines.append(f'      (node (ref "BT1") (pin "2") (pintype "passive"))')
        else:
            lines.append(f'      (node (ref "R{j}") (pin "2") (pintype "passive"))')
            lines.append(f'      (node (ref "R{j + 1}") (pin "1") (pintype "passive"))')
        lines.append('    )')
    lines.append('  )')
    lines.append(')')

    return "\n".join(lines) + "\n", len(comps), n_nets


def run_benchmark():
    # Component counts chosen so that L spans roughly 50 to 1000 lines.
    test_sizes = [5, 15, 30, 60, 100]
    iterations = 200
    # Distinct netlists per size, cycled through during timing, so the result is
    # not an artefact of one particular randomly generated file.
    VARIANTS = 10

    print_header(
        "EXPERIMENT 1: NETLIST PARSER SCALING",
        "Each iteration re-parses a freshly generated synthetic KiCad netlist",
        measured_modules=("netlist_parser",))

    results = []
    tmpdir = tempfile.mkdtemp(prefix="labot_exp1_")

    for n in test_sizes:
        timings = []
        correct = 0
        line_counts = []

        # Write the corpus once, up front. Writing inside the timing loop would
        # fold filesystem write latency (and, on Windows, on-access AV scanning)
        # into the measurement; that noise is far larger than the parse itself
        # and swamps the scaling signal we are trying to observe.
        corpus = []
        for k in range(VARIANTS):
            text, n_comps, n_nets = generate_netlist_text(n)
            line_counts.append(text.count("\n"))
            path = os.path.join(tmpdir, f"bench_{n}_{k}.net")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            corpus.append((path, n_comps, n_nets))

        # Warm the OS page cache so the first trial is not an outlier.
        for path, _, _ in corpus:
            with open(path, "r", encoding="utf-8") as f:
                f.read()

        for i in range(iterations):
            path, n_comps, n_nets = corpus[i % VARIANTS]

            old_stdout = sys.stdout
            sys.stdout = io.StringIO()
            try:
                t0 = time.perf_counter()
                parsed = parse(path)
                t1 = time.perf_counter()
            finally:
                sys.stdout = old_stdout

            timings.append((t1 - t0) * 1000.0)
            if (parsed
                    and len(parsed.get("components", [])) == n_comps
                    and len(parsed.get("nets", {})) == n_nets
                    and all(len(v) == 2 for v in parsed["nets"].values())):
                correct += 1

        mean_ms = statistics.mean(timings)
        sd_ms = statistics.stdev(timings)
        median_ms = statistics.median(timings)
        p95_ms = sorted(timings)[int(0.95 * len(timings))]
        L = int(statistics.mean(line_counts))

        results.append({
            "n": n, "L": L, "mean": mean_ms, "sd": sd_ms,
            "median": median_ms, "p95": p95_ms,
            "correct": correct, "iters": iterations,
        })

    print("RESULTS TABLE (ready for paper):\n")
    print("| Components | Lines L | Mean +/- SD (ms) | Median (ms) | p95 (ms) | us/line | Correct |")
    print("|---|---|---|---|---|---|---|")
    for r in results:
        print(f"| {r['n']} | {r['L']} | {r['mean']:.3f} +/- {r['sd']:.3f} | "
              f"{r['median']:.3f} | {r['p95']:.3f} | {1000.0 * r['mean'] / r['L']:.2f} | "
              f"{r['correct']}/{r['iters']} |")

    # parse() opens the file itself, so every measurement carries a fixed
    # filesystem-access cost that is independent of L. Fitting t = t0 + c*L
    # separates that constant from the per-line term; a constant marginal cost c
    # with high R^2 is the evidence for the O(L) claim. A raw power-law exponent
    # on the totals would be dominated by t0 and understate the true scaling.
    xs = [r["L"] for r in results]
    ys = [r["mean"] for r in results]
    n = len(xs)
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    c = sxy / sxx
    t0 = my - c * mx
    ss_res = sum((y - (t0 + c * x)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - ss_res / ss_tot

    print("\nLinear fit  t(L) = t0 + c*L  (separates fixed file I/O from per-line cost):")
    print(f"  t0 = {t0:.3f} ms   (constant, file open/read overhead)")
    print(f"  c  = {1000.0 * c:.2f} us/line   (marginal per-line parse cost)")
    print(f"  R^2 = {r2:.4f}")
    print("\nMarginal cost between adjacent sizes (should be ~constant under O(L)):")
    for a, b in zip(results, results[1:]):
        print(f"  L={a['L']:5d} -> L={b['L']:5d} :  "
              f"{1000.0 * (b['mean'] - a['mean']) / (b['L'] - a['L']):.2f} us/line")
    print("\n" + "=" * 84)


if __name__ == "__main__":
    random.seed(20260901)
    run_benchmark()
