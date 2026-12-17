"""
cognitive_synthesizer.py
------------------------
Inventory-aware synthesis for Cognitive Labot.

For every resistor in the netlist, in a fixed (natural-sorted) order:
  1. exact value in stock                      -> use it
  2. two stocked resistors in series/parallel  -> within TOLERANCE of target
  3. one stocked resistor of a nearby value    -> within TOLERANCE of target
  4. otherwise                                 -> the circuit is REFUSED

Changes made after the IEEE Access review (Access-2026-48661, comment 3):
  * Stock is reserved. A working copy of the inventory is decremented as each
    component is resolved, so two components can never be assigned the same
    physical part, and a later component sees only what is left.
  * One error limit (TOLERANCE, default 5 %) applies to combinations AND to
    single-part substitution. The old nearest-value fallback had no limit and
    accepted e.g. 100 kOhm for 220 Ohm.
  * Components are never dropped. If any component cannot be resolved, the
    netlist is returned unchanged with status "error". (Previously an
    unresolvable component was removed from the parts list and the call still
    returned status "ok".)
  * One value parser (values.py) is shared with the analyzer.
  * Every change is reported with the value actually used and its error, so
    the operator can confirm it (advisory mode) before anything moves.

The greedy order is deterministic but not globally optimal: a different order
could sometimes resolve a circuit that this pass refuses. It never produces an
infeasible plan.
"""

from __future__ import annotations

import copy
import re
from typing import Dict, List, Optional, Tuple

from values import parse_resistance, format_resistance

TOLERANCE = 0.05  # max relative error accepted for any synthesized or substituted value
EXACT_REL = 1e-6


def _natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def _stock_from_inventory(inventory: Dict) -> Dict[float, Dict]:
    """Aggregate tray inventory into {ohms: {"label": str, "count": int}}."""
    stock: Dict[float, Dict] = {}
    for meta in (inventory or {}).values():
        if str(meta.get("type", "")).upper() != "R":
            continue
        try:
            count = int(meta.get("count", 0))
        except (TypeError, ValueError):
            continue
        ohms = parse_resistance(meta.get("value", ""))
        if not ohms or count <= 0:
            continue
        entry = stock.setdefault(ohms, {"label": str(meta.get("value", "")), "count": 0})
        entry["count"] += count
    return stock


def _rel_err(actual: float, target: float) -> float:
    return abs(actual - target) / target


def _take(stock, ohms, n=1):
    stock[ohms]["count"] -= n


def _best_single(target: float, stock) -> Optional[Tuple[float, float]]:
    best = None
    for ohms, e in stock.items():
        if e["count"] < 1:
            continue
        err = _rel_err(ohms, target)
        if best is None or err < best[1]:
            best = (ohms, err)
    return best


def _best_pair(target: float, stock) -> Optional[Dict]:
    vals = sorted(o for o, e in stock.items() if e["count"] > 0)
    best = None
    for i, a in enumerate(vals):
        for b in vals[i:]:
            if a == b and stock[a]["count"] < 2:
                continue
            for mode, v in (("series", a + b), ("parallel", a * b / (a + b))):
                err = _rel_err(v, target)
                if best is None or err < best["err"]:
                    best = {"mode": mode, "parts": (a, b), "val": v, "err": err}
    return best


def _resolve(target: float, stock) -> Optional[Dict]:
    """Choose a realization for one resistor and reserve its parts in `stock`."""
    # 1. exact
    for ohms, e in stock.items():
        if e["count"] > 0 and _rel_err(ohms, target) <= EXACT_REL:
            _take(stock, ohms)
            return {"mode": "exact", "parts": (ohms,), "val": ohms, "err": 0.0}
    # 2./3. best of pair and single, both bounded by TOLERANCE.
    # A single part is preferred when it is at least as accurate (fewer insertions).
    single = _best_single(target, stock)
    pair = _best_pair(target, stock)
    choice = None
    if single and single[1] <= TOLERANCE:
        choice = {"mode": "substitute", "parts": (single[0],), "val": single[0], "err": single[1]}
    if pair and pair["err"] <= TOLERANCE and (choice is None or pair["err"] < choice["err"]):
        choice = pair
    if choice is None:
        return None
    for ohms in choice["parts"]:
        _take(stock, ohms)
    return choice


def _terminal_nets(nets: Dict, ref: str) -> Dict[str, str]:
    pins = {}
    for n_name, nodes in nets.items():
        for node in nodes:
            if node.get("ref") == ref:
                pins[str(node.get("pin"))] = n_name
    return pins


def _remove_component(nets, ref):
    for n in nets:
        nets[n] = [node for node in nets[n] if node.get("ref") != ref]


def _inject_pair(nets, comps, ref, mode, labels, n1, n2):
    ref_a, ref_b = f"{ref}_A", f"{ref}_B"
    comps.append({"ref": ref_a, "value": labels[0], "synthesized_from": ref})
    comps.append({"ref": ref_b, "value": labels[1], "synthesized_from": ref})
    if mode == "series":
        mid = f"NET_{ref}_MID"
        nets.setdefault(n1, []).append({"ref": ref_a, "pin": "1"})
        nets.setdefault(mid, []).append({"ref": ref_a, "pin": "2"})
        nets[mid].append({"ref": ref_b, "pin": "1"})
        nets.setdefault(n2, []).append({"ref": ref_b, "pin": "2"})
    else:
        for r in (ref_a, ref_b):
            nets.setdefault(n1, []).append({"ref": r, "pin": "1"})
            nets.setdefault(n2, []).append({"ref": r, "pin": "2"})


def plan_synthesis(parsed_netlist: Dict, inventory: Dict) -> Dict:
    """Resolve every resistor against a reserved copy of the stock.

    Returns {"ok": bool, "items": [...], "unresolved": [...], "remaining_stock": {...}}
    without modifying the netlist.
    """
    stock = _stock_from_inventory(inventory)
    items, unresolved = [], []
    comps = sorted(parsed_netlist.get("components", []) or [], key=lambda c: _natural_key(c.get("ref", "")))
    for c in comps:
        ref = str(c.get("ref", ""))
        ctype = str(c.get("type", ref[:1])).upper()
        if not ref.upper().startswith("R") or ctype[:1] != "R":
            continue
        target = parse_resistance(c.get("value", ""))
        if target is None or target <= 0:
            unresolved.append({"ref": ref, "value": c.get("value", ""), "reason": "value cannot be read"})
            continue
        choice = _resolve(target, stock)
        if choice is None:
            unresolved.append({
                "ref": ref, "value": c.get("value", ""),
                "reason": f"no stocked part or pair within {TOLERANCE:.0%} (after reserving parts for earlier components)",
            })
            continue
        choice.update({
            "ref": ref, "value": c.get("value", ""), "target": target,
            "labels": tuple(stock[o]["label"] for o in choice["parts"]),
        })
        items.append(choice)
    return {"ok": not unresolved, "items": items, "unresolved": unresolved,
            "remaining_stock": {format_resistance(o): e["count"] for o, e in stock.items()}}


def _describe(item) -> str:
    v = format_resistance(item["val"])
    if item["mode"] == "substitute":
        return f"{item['ref']} ({item['value']}) -> {item['labels'][0]} ({item['err']:.1%} error)"
    return (f"{item['ref']} ({item['value']}) -> {item['labels'][0]} {item['mode']} {item['labels'][1]}"
            f" = {v} ({item['err']:.1%} error)")


def synthesize_missing_components(parsed_netlist: Dict, inventory: Dict, apply_fixes: bool = False) -> Tuple[Dict, Dict]:
    """Check the whole circuit against stock; optionally rewrite the netlist.

    Returns (netlist, report). report["status"] is one of:
      "ok"                  - every part is in stock as drawn, or fixes were applied
      "confirmation_needed" - substitutions are needed and apply_fixes is False
      "error"               - at least one component cannot be realized; netlist unchanged
    """
    plan = plan_synthesis(parsed_netlist, inventory)
    if not plan["ok"]:
        lines = [f"{u['ref']} ({u['value']}): {u['reason']}" for u in plan["unresolved"]]
        return parsed_netlist, {"status": "error", "msg": "Cannot build with current stock. " + " | ".join(lines),
                                "unresolved": plan["unresolved"]}

    changes = [it for it in plan["items"] if it["mode"] != "exact"]
    if not changes:
        return parsed_netlist, {"status": "ok", "msg": "All components available."}

    alerts = [{"ref": it["ref"], "value": it["value"], "type": "synthesis" if len(it["parts"]) == 2 else "substitution",
               "msg": _describe(it), "error": it["err"], "realized_value": it["val"]} for it in changes]
    if not apply_fixes:
        return parsed_netlist, {"status": "confirmation_needed", "alerts": alerts}

    netlist = copy.deepcopy(parsed_netlist)
    nets = netlist.get("nets", {}) or {}
    comps = netlist.get("components", []) or []
    change_by_ref = {it["ref"]: it for it in changes}
    new_comps = [c for c in comps if c.get("ref") not in change_by_ref]
    for ref, it in change_by_ref.items():
        pins = _terminal_nets(nets, ref)
        n1, n2 = pins.get("1"), pins.get("2")
        if not n1 or not n2:
            return parsed_netlist, {"status": "error", "msg": f"{ref} does not have two connected pins; nothing changed."}
        _remove_component(nets, ref)
        if it["mode"] == "substitute":
            new_comps.append({"ref": ref, "value": it["labels"][0], "substituted_for": it["value"]})
            nets[n1].append({"ref": ref, "pin": "1"})
            nets[n2].append({"ref": ref, "pin": "2"})
        else:
            _inject_pair(nets, new_comps, ref, it["mode"], it["labels"], n1, n2)
    netlist["components"] = new_comps
    netlist["nets"] = nets
    return netlist, {"status": "ok", "msg": "Applied: " + " | ".join(a["msg"] for a in alerts), "applied": alerts}
