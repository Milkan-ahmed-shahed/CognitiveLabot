#!/usr/bin/env python3
"""
run_experiment_3_topology_recognition.py
Automated Verification for Experiment 3: Series/Parallel Topology Recognition

This script tests the graph reduction engine in circuit_analyzer.py against 5 standard
electronic topology test cases (Pure Series, Pure Parallel, Mixed Series-Parallel, etc.).
"""

import sys
import io
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

from circuit_analyzer import analyze_topology

TEST_CASES = [
    {
        "id": "T01",
        "name": "Pure Series Circuit (R1 + R2)",
        "expected_reduction": "series",
        "circuit": {
            "components": [
                {"ref": "BT1", "type": "V", "value": "9V"},
                {"ref": "R1", "type": "R", "value": "1k"},
                {"ref": "R2", "type": "R", "value": "2k"}
            ],
            "nets": {
                "Net-P": [{"ref": "BT1", "pin": "1"}, {"ref": "R1", "pin": "1"}],
                "Net-Mid": [{"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "1"}],
                "Net-N": [{"ref": "BT1", "pin": "2"}, {"ref": "R2", "pin": "2"}]
            }
        }
    },
    {
        "id": "T02",
        "name": "Pure Parallel Circuit (R1 || R2)",
        "expected_reduction": "parallel",
        "circuit": {
            "components": [
                {"ref": "BT1", "type": "V", "value": "9V"},
                {"ref": "R1", "type": "R", "value": "1k"},
                {"ref": "R2", "type": "R", "value": "1k"}
            ],
            "nets": {
                "Net-P": [{"ref": "BT1", "pin": "1"}, {"ref": "R1", "pin": "1"}, {"ref": "R2", "pin": "1"}],
                "Net-N": [{"ref": "BT1", "pin": "2"}, {"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "2"}]
            }
        }
    },
    {
        "id": "T03",
        "name": "Mixed Series-Parallel: R1 + (R2 || R3)",
        "expected_reduction": "mixed",
        "circuit": {
            "components": [
                {"ref": "BT1", "type": "V", "value": "12V"},
                {"ref": "R1", "type": "R", "value": "1k"},
                {"ref": "R2", "type": "R", "value": "2k"},
                {"ref": "R3", "type": "R", "value": "2k"}
            ],
            "nets": {
                "Net-P": [{"ref": "BT1", "pin": "1"}, {"ref": "R1", "pin": "1"}],
                "Net-Mid": [{"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "1"}, {"ref": "R3", "pin": "1"}],
                "Net-N": [{"ref": "BT1", "pin": "2"}, {"ref": "R2", "pin": "2"}, {"ref": "R3", "pin": "2"}]
            }
        }
    },
    {
        "id": "T04",
        "name": "Capacitor Parallel Combination (C1 || C2)",
        "expected_reduction": "parallel",
        "circuit": {
            "components": [
                {"ref": "BT1", "type": "V", "value": "5V"},
                {"ref": "C1", "type": "C", "value": "10uF"},
                {"ref": "C2", "type": "C", "value": "20uF"}
            ],
            "nets": {
                "Net-P": [{"ref": "BT1", "pin": "1"}, {"ref": "C1", "pin": "1"}, {"ref": "C2", "pin": "1"}],
                "Net-N": [{"ref": "BT1", "pin": "2"}, {"ref": "C1", "pin": "2"}, {"ref": "C2", "pin": "2"}]
            }
        }
    },
    {
        "id": "T05",
        "name": "Multi-Stage Ladder: R1 + (R2 || R3) + R4",
        "expected_reduction": "mixed",
        "circuit": {
            "components": [
                {"ref": "BT1", "type": "V", "value": "12V"},
                {"ref": "R1", "type": "R", "value": "500"},
                {"ref": "R2", "type": "R", "value": "1k"},
                {"ref": "R3", "type": "R", "value": "1k"},
                {"ref": "R4", "type": "R", "value": "500"}
            ],
            "nets": {
                "Net-P": [{"ref": "BT1", "pin": "1"}, {"ref": "R1", "pin": "1"}],
                "Net-Mid1": [{"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "1"}, {"ref": "R3", "pin": "1"}],
                "Net-Mid2": [{"ref": "R2", "pin": "2"}, {"ref": "R3", "pin": "2"}, {"ref": "R4", "pin": "1"}],
                "Net-N": [{"ref": "BT1", "pin": "2"}, {"ref": "R4", "pin": "2"}]
            }
        }
    }
]

import random
import copy

def classify_reduction(description: str) -> str:
    """Classifies an analyzer description as 'series', 'parallel', or 'mixed'
    based on which reduction-step phrases it contains. Used to verify that a
    circuit was not merely accepted as fault-free (is_simple=True) but was
    actually reduced via the expected combination of steps."""
    has_series = "in series with" in description
    has_parallel = "in parallel with" in description
    if has_series and has_parallel:
        return "mixed"
    if has_series:
        return "series"
    if has_parallel:
        return "parallel"
    return "none"

def permute_netlist(circuit):
    """Permutes netlist component ordering, net dictionary key ordering, and component values to test parser/analyzer input variance robustness."""
    c = copy.deepcopy(circuit)
    
    # Randomize E12 series values for resistors
    e12_values = ["100", "220", "470", "1k", "2.2k", "4.7k", "10k"]
    for comp in c["components"]:
        if comp.get("type") == "R":
            comp["value"] = random.choice(e12_values)
            
    # Shuffle component ordering
    random.shuffle(c["components"])
    
    # Shuffle net key ordering
    net_items = list(c["nets"].items())
    random.shuffle(net_items)
    c["nets"] = {k: v for k, v in net_items}
    
    return c

def run_experiment_3():
    print("\n" + "="*75)
    print(" [BENCHMARK] EXPERIMENT 3: SERIES/PARALLEL TOPOLOGY RECOGNITION (n=100 Trials)")
    print(" Testing robustness across randomized netlist orderings and E12 component values")
    print("="*75 + "\n")
    
    results = []
    iterations_per_topology = 100
    
    for tc in TEST_CASES:
        successes = 0
        mismatches = []
        last_desc = ""

        for trial in range(iterations_per_topology):
            permuted_circuit = permute_netlist(tc["circuit"])
            res = analyze_topology(permuted_circuit)
            is_simple = res.get("is_simple", False)
            last_desc = res.get("description", "")

            # A trial only counts as a success if the circuit was accepted
            # AND the reduction steps taken match the expected topology class
            # (series/parallel/mixed). Checking is_simple alone would pass
            # even if e.g. a parallel circuit were mislabeled as series.
            reduction = classify_reduction(last_desc) if is_simple else "rejected"
            if is_simple and reduction == tc["expected_reduction"]:
                successes += 1
            else:
                mismatches.append((trial, is_simple, reduction, last_desc))

        acc_pct = (successes / iterations_per_topology) * 100.0
        status = f"100% ({successes}/{iterations_per_topology})" if successes == iterations_per_topology else f"{acc_pct:.1f}% ({successes}/{iterations_per_topology})"

        results.append({
            "id": tc["id"],
            "name": tc["name"],
            "description": last_desc[:48] + "..." if len(last_desc) > 48 else last_desc,
            "status": status,
            "mismatches": mismatches
        })

    print("| Test Case | Topology Condition | Recognized Reduction Output | Success Rate (n=100) |")
    print("|---|---|---|---|")
    for r in results:
        print(f"| {r['id']} | {r['name']} | {r['description']} | {r['status']} |")

    any_mismatch = any(r["mismatches"] for r in results)
    if any_mismatch:
        print("\n[WARNING] Some trials did not match the expected reduction class:")
        for r in results:
            for trial, is_simple, reduction, desc in r["mismatches"][:3]:
                print(f"  {r['id']} trial {trial}: is_simple={is_simple} classified_as={reduction} desc={desc[:70]}")
    print("\n" + "="*75)

if __name__ == "__main__":
    run_experiment_3()
