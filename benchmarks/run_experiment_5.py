#!/usr/bin/env python3
"""
run_experiment_5.py — Automated Benchmark for Experiment 5: Layout Planner Scaling
Cognitive Labot Software Verification

Each of 500 iterations generates a FRESH random netlist with randomized E12 values,
shuffled component ordering, and randomized series/parallel topology mixing.
Reports mean ± SD, median, and p95 timing statistics.
"""

import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import time
import io
import json
import os
import random
import statistics
from typing import Dict, Set
from layout_planner import plan_layout, COLUMNS, MAX_ROW_ODD, FIRST_PART_ROW, ROW_STEP, PlanningError
from bench_provenance import print_header


def load_calibrated_slots() -> Set[str]:
    """The set of breadboard slot keys that actually have an (x, y, z) entry in
    mapping.json. A plan is only physically executable if every slot it names is
    in this set: the orchestrator resolves slot keys through mapping.json, so a
    slot with no calibration entry cannot be reached by the gantry."""
    here = os.path.dirname(os.path.realpath(__file__))
    for path in (os.path.join(here, "mapping.json"),
                 os.path.join(os.path.expanduser("~"), "CognitiveLabot", "mapping.json")):
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return set((data.get("positions") or {}).keys())
        except Exception:
            continue
    return set()


CALIBRATED_SLOTS = load_calibrated_slots()

# The planner gives every part (and the ground jumper) its own odd row, for
# gripper clearance, so the binding capacity constraint is row depth, not the
# 10-column width. With rows 1..28
# calibrated in mapping.json, the usable odd rows are 1, 3, ..., 27.
_BOARD_ROWS = sorted({int("".join(ch for ch in s if ch.isdigit()))
                      for s in CALIBRATED_SLOTS
                      if s and s[0] in COLUMNS and s[1:].isdigit()})
MAX_BOARD_ROW = max(_BOARD_ROWS) if _BOARD_ROWS else MAX_ROW_ODD
# Addressable single-component slot keys on odd rows across all columns.
TOTAL_SLOTS = len(COLUMNS) * ((MAX_BOARD_ROW + 1) // 2)
# Parts placeable in one plan: one odd row each from FIRST_PART_ROW, and one
# more row for the ground jumper (row 1 is the notional supply slot).
PLAN_CAPACITY = (MAX_ROW_ODD - FIRST_PART_ROW) // ROW_STEP + 1 - 1

E12_VALUES = ["100", "120", "150", "180", "220", "270", "330", "390",
              "470", "560", "680", "820", "1k", "1.2k", "1.5k", "1.8k",
              "2.2k", "2.7k", "3.3k", "3.9k", "4.7k", "5.6k", "6.8k",
              "8.2k", "10k"]

def generate_random_netlist(n_components: int, max_series: int = 9) -> Dict:
    """
    Generates a fresh random netlist for each iteration.
    - Randomized E12 component values
    - Shuffled component ordering
    - Randomized series/parallel topology mixing
    """
    components = []
    nets = {}
    chain_nets = []

    # Create components with random E12 values
    refs = [f"R{i}" for i in range(1, n_components + 1)]
    random.shuffle(refs)  # Shuffle reference designator ordering

    series_count = 0
    for idx, ref in enumerate(refs):
        components.append({
            "ref": ref,
            "type": "R",
            "value": random.choice(E12_VALUES)
        })

        # Build a mixed series-parallel topology:
        # ~70% series chain links, ~30% parallel branches
        i = idx + 1
        force_parallel = (series_count >= max_series)
        if (random.random() < 0.3 or force_parallel) and chain_nets:
            # Parallel: connect across same two nets as an existing branch
            chosen_pair = random.choice(chain_nets)
            net_in, net_out = chosen_pair
        else:
            # Series chain step
            net_in = f"Net_{series_count}" if series_count > 0 else "GND"
            series_count += 1
            net_out = f"Net_{series_count}"
            chain_nets.append((net_in, net_out))

        nets.setdefault(net_in, []).append({"ref": ref, "pin": "1"})
        nets.setdefault(net_out, []).append({"ref": ref, "pin": "2"})

    # Off-board supply across the chain: positive at the far end, negative = GND.
    components.append({"ref": "V1", "type": "V", "value": "10V"})
    nets.setdefault(f"Net_{series_count}", []).append({"ref": "V1", "pin": "1"})
    nets["GND"].append({"ref": "V1", "pin": "2"})

    # Shuffle the component list order
    random.shuffle(components)

    return {"components": components, "nets": nets}

def run_benchmark():
    # Sized to the planner's real ceiling of PLAN_CAPACITY components per plan.
    # Benchmarking beyond it would time plans that name uncalibrated slots and
    # therefore cannot be executed on the physical board.
    test_sizes = [2, 5, 8, 10, PLAN_CAPACITY]
    iterations = 500

    print_header(
        "EXPERIMENT 5: LAYOUT PLANNER SCALING",
        "Each iteration uses a freshly generated random netlist",
        measured_modules=("layout_planner",))
    print(f"Calibrated board slot keys in mapping.json: {len(CALIBRATED_SLOTS)}")
    print(f"Addressable odd-row slots (10 cols x rows 1..{MAX_BOARD_ROW}): {TOTAL_SLOTS}")
    print(f"Parts placeable per plan (one row each, plus one row for the ground jumper): {PLAN_CAPACITY}\n")

    results = []

    for n in test_sizes:
        timings = []
        successes = 0
        realisable = 0

        old_stdout = sys.stdout
        for trial in range(iterations):
            netlist = generate_random_netlist(n)

            sys.stdout = io.StringIO()
            try:
                start_time = time.perf_counter()
                try:
                    full = plan_layout(netlist, sorted(CALIBRATED_SLOTS) or None)
                except PlanningError:
                    full = None
                end_time = time.perf_counter()
            finally:
                sys.stdout = old_stdout
            plan = {} if full is None else {r: s for r, s in full["placement"].items() if r != "V1"}
            jumper_slots = [] if full is None else [x for j in full["jumpers"] for x in (j["gr_slot"], j["board_slot"])]

            elapsed_ms = (end_time - start_time) * 1000.0
            timings.append(elapsed_ms)

            # Assignment success: every component placed, no two sharing a slot.
            if len(plan) == n and len(set(plan.values())) == n:
                successes += 1
                # Physical realisability is the stricter and more meaningful
                # check: every assigned slot must exist in mapping.json, or the
                # orchestrator cannot resolve it to a gantry coordinate.
                if CALIBRATED_SLOTS and all(s in CALIBRATED_SLOTS for s in list(plan.values()) + jumper_slots):
                    realisable += 1

        # Compute statistics
        mean_ms = statistics.mean(timings)
        sd_ms = statistics.stdev(timings)
        median_ms = statistics.median(timings)
        p95_ms = sorted(timings)[int(0.95 * len(timings))]

        occupancy_pct = (n / PLAN_CAPACITY) * 100.0
        success_pct = (successes / iterations) * 100.0
        realisable_pct = (realisable / iterations) * 100.0

        results.append({
            "components": f"{n} (Capacity)" if n == PLAN_CAPACITY else str(n),
            "occupancy": f"{occupancy_pct:.1f}%",
            "iterations": iterations,
            "mean_sd": f"{mean_ms:.3f} +/- {sd_ms:.3f}",
            "median": f"{median_ms:.3f}",
            "p95": f"{p95_ms:.3f}",
            "success": f"{success_pct:.0f}% ({successes}/{iterations})",
            "realisable": f"{realisable_pct:.0f}% ({realisable}/{iterations})"
        })

    # Print Formatted Table for Paper
    print("RESULTS TABLE (Ready for paper):\n")
    print("| # Components | Row occupancy | Iters | Mean +/- SD (ms) | Median (ms) | p95 (ms) | Assigned | Physically realisable |")
    print("|---|---|---|---|---|---|---|---|")
    for r in results:
        print(f"| {r['components']} | {r['occupancy']} | {r['iterations']} | {r['mean_sd']} | "
              f"{r['median']} | {r['p95']} | {r['success']} | {r['realisable']} |")

    # The planner rescans the whole unplaced list on every placement, so its
    # cost is quadratic in component count, not linear in the column count.
    # Over the deployable range (N <= 14) the absolute times are so small that
    # OS scheduling noise dominates, so the exponent is also measured over a
    # wider synthetic sweep on an unbounded grid model. That sweep exists only
    # to characterise asymptotic behaviour; those layouts are NOT physically
    # realisable on the 28-row board and are not reported as such.
    import math
    print("\nObserved scaling over the deployable range (medians, time ~ N^k):")
    pts = [(int(str(r["components"]).split()[0]), float(r["median"])) for r in results]
    for (a, ta), (b, tb) in zip(pts, pts[1:]):
        print(f"  N={a:3d} -> N={b:3d} :  k = {math.log(tb / ta) / math.log(b / a):.2f}")
    print(f"  overall        :  k = "
          f"{math.log(pts[-1][1] / pts[0][1]) / math.log(pts[-1][0] / pts[0][0]):.2f}")

    print("\nAsymptotic sweep (unbounded grid model, NOT physically realisable):")
    sweep = []
    old_stdout = sys.stdout
    for n in (10, 20, 40, 80, 160):
        ts = []
        for _ in range(200):
            netlist = generate_random_netlist(n, max_series=n)
            sys.stdout = io.StringIO()
            try:
                t0 = time.perf_counter()
                plan_layout(netlist, enforce_bounds=False)
                t1 = time.perf_counter()
            finally:
                sys.stdout = old_stdout
            ts.append((t1 - t0) * 1000.0)
        sweep.append((n, statistics.median(ts)))
        print(f"  N={n:4d}  median = {sweep[-1][1]:.3f} ms")
    for (a, ta), (b, tb) in zip(sweep, sweep[1:]):
        print(f"    N={a:4d} -> N={b:4d} :  k = {math.log(tb / ta) / math.log(b / a):.2f}")
    print(f"    overall          :  k = "
          f"{math.log(sweep[-1][1] / sweep[0][1]) / math.log(sweep[-1][0] / sweep[0][0]):.2f}")
    print("\n" + "="*80)

if __name__ == "__main__":
    run_benchmark()
