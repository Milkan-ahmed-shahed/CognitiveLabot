#!/usr/bin/env python3
"""
run_experiment_2_fault_detection.py
Automated Verification for Experiment 2: Short-Circuit & Open-Circuit Detection

Tests the fault-detection logic in circuit_analyzer.analyze_topology() against a
suite of 40 structurally distinct circuit instances spanning five operational
conditions:

    20  fault-free complete circuits          (expect: no fault)
    10  open-circuit disconnected nets        (expect: fault)
     5  direct battery-terminal short circuits(expect: fault)
     3  component terminal self-shorts        (expect: fault)
     2  floating / unconnected component pins (expect: fault)

Why the classifier is not just `not is_simple`
----------------------------------------------
analyze_topology() returns is_simple=False for two different reasons: a genuine
electrical fault, and a fault-free circuit it cannot series-parallel reduce
("too complex to simplify", "no valid power source"). Collapsing both into
"fault detected" would silently score a non-reducible but perfectly sound
circuit as a true positive. classify() therefore reads the returned description
and separates FAULT from NOT_REDUCIBLE, so this experiment measures fault
detection rather than reducibility.
"""

import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

from circuit_analyzer import analyze_topology
from bench_provenance import print_header

# ---------------------------------------------------------------------------
# Circuit builders
# ---------------------------------------------------------------------------

def _series_chain(values, source=("BT1", "V", "9V"), prefix="R", ctype="R"):
    """Source in series with len(values) elements around a single loop."""
    n = len(values)
    comps = [{"ref": source[0], "type": source[1], "value": source[2]}]
    nets = {}
    for i, v in enumerate(values, start=1):
        comps.append({"ref": f"{prefix}{i}", "type": ctype, "value": v})
    # BT1/1 -- N0 -- R1 -- N1 -- R2 ... Rn -- Nn -- BT1/2
    nets["N0"] = [{"ref": source[0], "pin": "1"}, {"ref": f"{prefix}1", "pin": "1"}]
    for i in range(1, n):
        nets[f"N{i}"] = [{"ref": f"{prefix}{i}", "pin": "2"},
                         {"ref": f"{prefix}{i+1}", "pin": "1"}]
    nets[f"N{n}"] = [{"ref": f"{prefix}{n}", "pin": "2"}, {"ref": source[0], "pin": "2"}]
    return {"components": comps, "nets": nets}


def _parallel_bank(values, source=("BT1", "V", "9V"), prefix="R", ctype="R"):
    """Source across a bank of len(values) elements sharing both terminals."""
    comps = [{"ref": source[0], "type": source[1], "value": source[2]}]
    top = [{"ref": source[0], "pin": "1"}]
    bot = [{"ref": source[0], "pin": "2"}]
    for i, v in enumerate(values, start=1):
        ref = f"{prefix}{i}"
        comps.append({"ref": ref, "type": ctype, "value": v})
        top.append({"ref": ref, "pin": "1"})
        bot.append({"ref": ref, "pin": "2"})
    return {"components": comps, "nets": {"N0": top, "N1": bot}}


def _series_parallel(series_vals, parallel_vals, source=("BT1", "V", "9V")):
    """Source -- series_vals in a chain -- then a parallel bank -- back to source."""
    ns = len(series_vals)
    comps = [{"ref": source[0], "type": source[1], "value": source[2]}]
    nets = {}
    for i, v in enumerate(series_vals, start=1):
        comps.append({"ref": f"R{i}", "type": "R", "value": v})
    nets["N0"] = [{"ref": source[0], "pin": "1"}, {"ref": "R1", "pin": "1"}]
    for i in range(1, ns):
        nets[f"N{i}"] = [{"ref": f"R{i}", "pin": "2"}, {"ref": f"R{i+1}", "pin": "1"}]
    # Node between the chain and the bank.
    mid = f"N{ns}"
    nets[mid] = [{"ref": f"R{ns}", "pin": "2"}]
    bot = [{"ref": source[0], "pin": "2"}]
    for j, v in enumerate(parallel_vals, start=ns + 1):
        ref = f"R{j}"
        comps.append({"ref": ref, "type": "R", "value": v})
        nets[mid].append({"ref": ref, "pin": "1"})
        bot.append({"ref": ref, "pin": "2"})
    nets[f"N{ns + 1}"] = bot
    return {"components": comps, "nets": nets}


def _with_open_net(circuit, victim_ref, pin="2"):
    """Detach one pin onto a net of its own, creating a degree-1 net."""
    import copy
    c = copy.deepcopy(circuit)
    for name, nodes in c["nets"].items():
        c["nets"][name] = [nd for nd in nodes
                           if not (nd["ref"] == victim_ref and str(nd["pin"]) == pin)]
    c["nets"]["N_OPEN"] = [{"ref": victim_ref, "pin": pin}]
    # Drop any net left empty by the removal.
    c["nets"] = {k: v for k, v in c["nets"].items() if v}
    return c


def _with_floating_pin(circuit, victim_ref, pin="2"):
    """Remove one pin from every net entirely, leaving no degree-1 net behind."""
    import copy
    c = copy.deepcopy(circuit)
    for name, nodes in c["nets"].items():
        c["nets"][name] = [nd for nd in nodes
                           if not (nd["ref"] == victim_ref and str(nd["pin"]) == pin)]
    c["nets"] = {k: v for k, v in c["nets"].items() if len(v) >= 2}
    return c


def _with_self_short(circuit, victim_ref):
    """Tie both terminals of one component to a single net."""
    import copy
    c = copy.deepcopy(circuit)
    for name, nodes in c["nets"].items():
        c["nets"][name] = [nd for nd in nodes if nd["ref"] != victim_ref]
    c["nets"]["N_SHORT"] = [{"ref": victim_ref, "pin": "1"},
                            {"ref": victim_ref, "pin": "2"}]
    c["nets"] = {k: v for k, v in c["nets"].items() if v}
    return c


# ---------------------------------------------------------------------------
# Test-case construction: 20 / 10 / 5 / 3 / 2
# ---------------------------------------------------------------------------

def build_test_cases():
    cases = []
    idx = 1

    def add(name, category, expected_fault, circuit):
        nonlocal idx
        cases.append({"id": f"TC{idx:02d}", "name": name, "category": category,
                      "expected_fault": expected_fault, "circuit": circuit})
        idx += 1

    # --- 20 fault-free complete circuits, spanning topology and value scale ---
    normals = [
        ("Series x2 (100R, 220R)",        _series_chain(["100", "220"])),
        ("Series x3 (1k, 2.2k, 4.7k)",    _series_chain(["1k", "2.2k", "4.7k"])),
        ("Series x4 (220R equal)",        _series_chain(["220", "220", "220", "220"])),
        ("Series x5 (E12 mixed)",         _series_chain(["100", "330", "1k", "3.3k", "10k"])),
        ("Series x4 (2.2k equal)",        _series_chain(["2.2k"] * 4)),
        ("Series x4 (4.7k equal)",        _series_chain(["4.7k"] * 4)),
        ("Parallel x2 (1k, 1k)",          _parallel_bank(["1k", "1k"])),
        ("Parallel x3 (470R mixed)",      _parallel_bank(["470", "680", "1k"])),
        ("Parallel x4 (220R equal)",      _parallel_bank(["220"] * 4)),
        ("Parallel x4 (2.2k equal)",      _parallel_bank(["2.2k"] * 4)),
        ("Parallel x4 (4.7k equal)",      _parallel_bank(["4.7k"] * 4)),
        ("Parallel x5 (10k equal)",       _parallel_bank(["10k"] * 5)),
        ("Series-parallel R1+(R2||R3)",   _series_parallel(["1k"], ["2.2k", "3.3k"])),
        ("Series-parallel R1+R2+(R3||R4)", _series_parallel(["1k", "1k"], ["470", "470"])),
        ("Ladder R1+(R2||R3||R4)",        _series_parallel(["330"], ["1k", "1k", "1k"])),
        ("Ladder R1+R2+R3+(R4||R5)",      _series_parallel(["100", "220", "330"], ["1k", "2.2k"])),
        ("Capacitor parallel x2",         _parallel_bank(["10uF", "22uF"], prefix="C", ctype="C")),
        ("Capacitor series x2",           _series_chain(["10uF", "10uF"], prefix="C", ctype="C")),
        ("Capacitor parallel x3",         _parallel_bank(["1uF", "10uF", "100uF"], prefix="C", ctype="C")),
        ("Series x2 with BT source ref",  _series_chain(["680", "820"], source=("BT1", "BT", "12V"))),
    ]
    for name, ckt in normals:
        add(name, "Normal Circuit (OK)", False, ckt)

    # --- 10 open-circuit disconnected nets, varied position in the topology ---
    opens = [
        ("Open at R1 pin2, series x2",    _with_open_net(_series_chain(["100", "220"]), "R1")),
        ("Open at R2 pin2, series x3",    _with_open_net(_series_chain(["1k", "2.2k", "4.7k"]), "R2")),
        ("Open at R4 pin2, series x4",    _with_open_net(_series_chain(["220"] * 4), "R4")),
        ("Open at R1 pin1, series x4",    _with_open_net(_series_chain(["2.2k"] * 4), "R1", pin="1")),
        ("Open at R3 pin1, series x5",    _with_open_net(_series_chain(["100", "330", "1k", "3.3k", "10k"]), "R3", pin="1")),
        ("Open at R1 pin2, parallel x2",  _with_open_net(_parallel_bank(["1k", "1k"]), "R1")),
        ("Open at R3 pin1, parallel x4",  _with_open_net(_parallel_bank(["220"] * 4), "R3", pin="1")),
        ("Open at R2 pin2, parallel x3",  _with_open_net(_parallel_bank(["470", "680", "1k"]), "R2")),
        ("Open at R2 pin2, series-par",   _with_open_net(_series_parallel(["1k"], ["2.2k", "3.3k"]), "R2")),
        ("Open at C1 pin2, cap parallel", _with_open_net(_parallel_bank(["10uF", "22uF"], prefix="C", ctype="C"), "C1")),
    ]
    for name, ckt in opens:
        add(name, "Open Connection Net", True, ckt)

    # --- 5 direct battery-terminal shorts ---
    shorts = [
        ("BT1 terminals shorted, series x2",   _with_self_short(_series_chain(["100", "220"]), "BT1")),
        ("BT1 terminals shorted, series x4",   _with_self_short(_series_chain(["220"] * 4), "BT1")),
        ("BT1 terminals shorted, parallel x4", _with_self_short(_parallel_bank(["220"] * 4), "BT1")),
        ("BT1 terminals shorted, series-par",  _with_self_short(_series_parallel(["1k"], ["2.2k", "3.3k"]), "BT1")),
        ("BT1 terminals shorted, cap bank",    _with_self_short(_parallel_bank(["10uF", "22uF"], prefix="C", ctype="C"), "BT1")),
    ]
    for name, ckt in shorts:
        add(name, "Battery Terminal Short", True, ckt)

    # --- 3 component terminal self-shorts ---
    self_shorts = [
        ("R1 both terminals tied, series x3",   _with_self_short(_series_chain(["1k", "2.2k", "4.7k"]), "R1")),
        ("R3 both terminals tied, series x4",   _with_self_short(_series_chain(["220"] * 4), "R3")),
        ("R2 both terminals tied, parallel x3", _with_self_short(_parallel_bank(["470", "680", "1k"]), "R2")),
    ]
    for name, ckt in self_shorts:
        add(name, "Component Self-Short", True, ckt)

    # --- 2 floating / unconnected component pins ---
    floats = [
        ("R2 pin2 unconnected, series x3",   _with_floating_pin(_series_chain(["1k", "2.2k", "4.7k"]), "R2")),
        ("R3 pin2 unconnected, parallel x4", _with_floating_pin(_parallel_bank(["220"] * 4), "R3")),
    ]
    for name, ckt in floats:
        add(name, "Floating Component Pin", True, ckt)

    return cases


TEST_CASES = build_test_cases()

# Order matters: "short" is checked before "open" because the short-circuit
# messages also contain the word "circuit".
_FAULT_MARKERS = ("open connection", "floating", "short circuit", "circuit error")
_NONFAULT_MARKERS = ("too complex to simplify", "no valid power source")


def classify(result):
    """Returns 'FAULT', 'NOT_REDUCIBLE', or 'OK'."""
    desc = str(result.get("description", "")).lower()
    if result.get("is_simple", False):
        return "OK"
    if any(m in desc for m in _NONFAULT_MARKERS):
        return "NOT_REDUCIBLE"
    if any(m in desc for m in _FAULT_MARKERS):
        return "FAULT"
    return "NOT_REDUCIBLE"


def run_experiment_2():
    print_header(
        "EXPERIMENT 2: SHORT-CIRCUIT & OPEN-CIRCUIT FAULT DETECTION",
        f"{len(TEST_CASES)} structurally distinct circuit instances across 5 conditions",
        measured_modules=("circuit_analyzer",))

    per_category = {}
    failures = []

    for tc in TEST_CASES:
        res = analyze_topology(tc["circuit"])
        verdict = classify(res)
        detected_fault = (verdict == "FAULT")
        correct = (detected_fault == tc["expected_fault"])

        cat = per_category.setdefault(
            tc["category"], {"n": 0, "correct": 0, "not_reducible": 0})
        cat["n"] += 1
        cat["correct"] += int(correct)
        if verdict == "NOT_REDUCIBLE":
            cat["not_reducible"] += 1
        if not correct:
            failures.append((tc, verdict, res.get("description", "")))

    print("| Condition Type | Trials (n) | Correct | Misclassified | Accuracy |")
    print("|---|---|---|---|---|")
    order = ["Normal Circuit (OK)", "Open Connection Net", "Battery Terminal Short",
             "Component Self-Short", "Floating Component Pin"]
    tot_n = tot_c = 0
    for cat in order:
        d = per_category.get(cat)
        if not d:
            continue
        tot_n += d["n"]
        tot_c += d["correct"]
        print(f"| {cat} | {d['n']} | {d['correct']} | {d['n'] - d['correct']} | "
              f"{100.0 * d['correct'] / d['n']:.1f}% |")
    print(f"| **Total** | **{tot_n}** | **{tot_c}** | **{tot_n - tot_c}** | "
          f"**{100.0 * tot_c / tot_n:.1f}%** |")

    nr = sum(d["not_reducible"] for d in per_category.values())
    print(f"\nInstances returning NOT_REDUCIBLE (no fault, but not series-parallel "
          f"reducible): {nr}")

    if failures:
        print("\nMisclassified instances:")
        for tc, verdict, desc in failures:
            print(f"  {tc['id']} [{tc['category']}] expected_fault="
                  f"{tc['expected_fault']} got={verdict}  :: {desc[:70]}")
    print("\n" + "=" * 96)


if __name__ == "__main__":
    run_experiment_2()
