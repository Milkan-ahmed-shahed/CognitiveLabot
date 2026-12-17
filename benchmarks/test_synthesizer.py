"""Synthesizer and value-parser tests (IEEE Access review, comment 3).

Usage:  python test_synthesizer.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))

import circuit_analyzer  # noqa: E402
import cognitive_synthesizer as cs  # noqa: E402
import values  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def inv(*items):
    return {f"T{i}": {"type": "R", "value": v, "count": n} for i, (v, n) in enumerate(items)}


def circuit(*vals):
    """Series chain V1 -> R1 -> ... -> Rn -> GND."""
    comps = [{"ref": "V1", "type": "V", "value": "10V"}]
    nets = {"VCC": [{"ref": "V1", "pin": "1"}], "GND": [{"ref": "V1", "pin": "2"}]}
    prev = "VCC"
    for i, v in enumerate(vals, start=1):
        nxt = "GND" if i == len(vals) else f"N{i}"
        comps.append({"ref": f"R{i}", "type": "R", "value": v})
        nets.setdefault(prev, []).append({"ref": f"R{i}", "pin": "1"})
        nets.setdefault(nxt, []).append({"ref": f"R{i}", "pin": "2"})
        prev = nxt
    return {"components": comps, "nets": nets}


print("1) one value parser for all modules")
for text, expect in [("4k7", 4700), ("4.7k", 4700), ("470R", 470), ("1M", 1e6), ("2M2", 2.2e6),
                     ("R47", 0.47), ("100", 100), ("10 kOhm", 1e4), ("1meg", 1e6)]:
    got = values.parse_resistance(text)
    check(f"parse {text!r} = {expect:g}", got is not None and abs(got - expect) < 1e-9 * expect, f"got {got}")
check("analyzer and synthesizer agree on 4k7",
      circuit_analyzer.parse_value("4k7", "R") == values.parse_resistance("4k7") == 4700)
check("unreadable value returns None", values.parse_resistance("4x7") is None)
for text, expect in [("10uF", 10e-6), ("4u7", 4.7e-6), ("100n", 1e-7), ("22p", 22e-12)]:
    got = values.parse_capacitance(text)
    check(f"parse {text!r}", got is not None and abs(got - expect) < 1e-9 * expect, f"got {got}")

print("\n2) stock is reserved across the whole circuit")
nl = circuit("3k", "3k")
out, rep = cs.synthesize_missing_components(nl, inv(("1k", 1), ("2k", 1)), apply_fixes=True)
check("two 3k from one 1k + one 2k: refused (second has no parts left)", rep["status"] == "error", rep.get("msg", "")[:80])
out, rep = cs.synthesize_missing_components(nl, inv(("1k", 2), ("2k", 2)), apply_fixes=True)
check("two 3k from two 1k + two 2k: accepted", rep["status"] == "ok", rep.get("msg", "")[:80])
used = [c["value"] for c in out["components"] if c["ref"].startswith("R")]
check("  ... and uses exactly 2 x 1k + 2 x 2k", sorted(used) == ["1k", "1k", "2k", "2k"], str(used))
out, rep = cs.synthesize_missing_components(circuit("220", "220", "220"), inv(("220", 2)), apply_fixes=True)
check("three 220 with two in stock: refused", rep["status"] == "error")

print("\n3) one error limit for every substitution")
out, rep = cs.synthesize_missing_components(circuit("220"), inv(("100k", 5)), apply_fixes=True)
check("220 with only 100k in stock: refused (was accepted, 45 000 % error)", rep["status"] == "error", rep.get("msg", "")[:70])
out, rep = cs.synthesize_missing_components(circuit("215"), inv(("220", 1)), apply_fixes=False)
check("215 with 220 in stock (2.3 %): offered for confirmation", rep["status"] == "confirmation_needed")
check("  ... alert states the error", "2.3%" in rep["alerts"][0]["msg"], rep["alerts"][0]["msg"])
out, rep = cs.synthesize_missing_components(circuit("200"), inv(("220", 1)), apply_fixes=True)
check("200 with only 220 (10 %): refused", rep["status"] == "error")

print("\n4) components are never dropped")
nl = circuit("1k", "2k")
out, rep = cs.synthesize_missing_components(nl, {}, apply_fixes=True)
check("empty inventory: status error", rep["status"] == "error")
check("  ... netlist returned unchanged", out == nl)

print("\n5) advisory mode does not change the netlist")
nl = circuit("320")
out, rep = cs.synthesize_missing_components(nl, inv(("220", 1), ("100", 1)), apply_fixes=False)
check("320 = 220 + 100 needs confirmation", rep["status"] == "confirmation_needed")
check("  ... netlist unchanged before confirmation", out == nl)

print("\n6) substituted values flow into the analyzer's prediction")
out, rep = cs.synthesize_missing_components(circuit("320", "100"), inv(("220", 1), ("100", 2)), apply_fixes=True)
an = circuit_analyzer.analyze_topology(out)
check("R1=320 built as 220+100, R2=100: analyzer R_eq = 420", an["status"] == "OK" and abs(an["equivalent_value"] - 420) < 1e-9,
      f"{an['status']} {an.get('equivalent_value')}")
out, rep = cs.synthesize_missing_components(circuit("215"), inv(("220", 1)), apply_fixes=True)
an = circuit_analyzer.analyze_topology(out)
check("215 substituted by 220: analyzer uses 220", abs(an["equivalent_value"] - 220) < 1e-9, str(an.get("equivalent_value")))

print("\n" + ("ALL PASS" if not failures else f"{len(failures)} FAILURE(S): {failures}"))
sys.exit(1 if failures else 0)
