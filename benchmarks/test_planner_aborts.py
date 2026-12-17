"""Spatial-validation abort tests for layout_planner.

Covers the three conditions that previously degraded silently and allowed the
validation gate to pass a plan the gantry cannot execute correctly:

  1. column overflow  - a series chain longer than len(COLUMNS) was clamped to
                        the rightmost column, so the component no longer bridged
                        the intended rail pair (electrically wrong).
  2. row exhaustion   - a plan longer than m_max was assigned rows with no entry
                        in mapping.json, so the slot was unreachable.
  3. realizability    - every slot key a passing plan emits must exist in the
                        calibrated coordinate file.
  4. ground jumper     - the jumper is counted in the capacity and planned
                        inside the grid. At capacity the old rule put it on
                        row 29, which does not exist (review comment 4).

Runs without hardware.  Usage:  python test_planner_aborts.py
"""
import json
import os
import re
import sys

# layout_planner prints emoji on the success path; a cp1252 console (Windows
# default) raises UnicodeEncodeError on those, so force UTF-8 before importing.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import layout_planner
from layout_planner import PlanningError, COLUMNS, MAX_ROW_ODD, ROW_STEP, FIRST_PART_ROW

# Slots per build for parts AND ground jumpers (row 1 is the notional supply).
M_MAX = (MAX_ROW_ODD - FIRST_PART_ROW) // ROW_STEP + 1
failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def series_chain(n):
    """n resistors in a single series chain between rails N0 and N{n}, plus a source."""
    comps = [{"ref": "BT1", "type": "BT", "value": "12V"}]
    nets = {"N0": [{"ref": "BT1", "pin": "1"}]}
    for i in range(1, n + 1):
        comps.append({"ref": f"R{i}", "type": "R", "value": "220"})
        nets.setdefault(f"N{i-1}", []).append({"ref": f"R{i}", "pin": "1"})
        nets.setdefault(f"N{i}", []).append({"ref": f"R{i}", "pin": "2"})
    nets.setdefault(f"N{n}", []).append({"ref": "BT1", "pin": "2"})
    return {"components": comps, "nets": nets}


def parallel_bank(n):
    """n resistors all bridging the same two rails, plus a source."""
    comps = [{"ref": "BT1", "type": "BT", "value": "12V"}]
    nets = {"VCC": [{"ref": "BT1", "pin": "1"}], "GND": [{"ref": "BT1", "pin": "2"}]}
    for i in range(1, n + 1):
        comps.append({"ref": f"R{i}", "type": "R", "value": "220"})
        nets["VCC"].append({"ref": f"R{i}", "pin": "1"})
        nets["GND"].append({"ref": f"R{i}", "pin": "2"})
    return {"components": comps, "nets": nets}


def plan(netlist):
    return layout_planner.generate_placement_plan(netlist)


print(f"layout_planner: COLUMNS={len(COLUMNS)} ({COLUMNS[0]}-{COLUMNS[-1]}), "
      f"MAX_ROW_ODD={MAX_ROW_ODD}, m_max={M_MAX}\n")

# --- 1. column overflow aborts -------------------------------------------------
print("1) column overflow")
try:
    plan(series_chain(len(COLUMNS) + 2))
    check("chain longer than COLUMNS raises PlanningError", False, "no exception raised")
except PlanningError as e:
    check("chain longer than COLUMNS raises PlanningError", True, str(e)[:60])
except Exception as e:
    check("chain longer than COLUMNS raises PlanningError", False,
          f"wrong type {type(e).__name__}: {e}")

# --- 2. row exhaustion aborts (topology-independent) ---------------------------
print("\n2) row exhaustion")
try:
    plan(parallel_bank(M_MAX + 3))
    check("parallel bank beyond m_max raises PlanningError", False, "no exception raised")
except PlanningError as e:
    check("parallel bank beyond m_max raises PlanningError", True, str(e)[:60])
except Exception as e:
    check("parallel bank beyond m_max raises PlanningError", False,
          f"wrong type {type(e).__name__}: {e}")

# --- 3. plans at or under capacity still succeed, and are realizable -----------
print("\n3) realizable plans still pass")
mapping_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mapping.json")
positions = json.load(open(mapping_path, encoding="utf-8")).get("positions", {})

for n in (2, 5, 8, len(COLUMNS) - 1):
    try:
        p = plan(series_chain(n))
        assigned = len(p) == n + 1
        unique = len(set(p.values())) == len(p)
        missing = [s for s in p.values() if s not in positions]
        check(f"series n={n}: assigned/unique/realizable", assigned and unique and not missing,
              f"{len(p)} slots" + (f", missing from mapping.json: {missing}" if missing else ""))
    except Exception as e:
        check(f"series n={n}: assigned/unique/realizable", False,
              f"{type(e).__name__}: {e}")

def full_plan(netlist):
    return layout_planner.plan_layout(netlist, list(positions.keys()))


def all_slots(pl):
    out = list(pl["placement"].values())
    for j in pl["jumpers"]:
        out += [j["gr_slot"], j["board_slot"]]
    return out


try:
    pl = full_plan(parallel_bank(M_MAX - 1))
    slots = all_slots(pl)
    missing = [s for s in slots if s not in positions]
    jrow = pl["jumpers"][0]["row"]
    check(f"parallel n={M_MAX-1} + jumper at capacity: realizable, jumper on row {jrow}",
          not missing and len(slots) == len(set(slots)) and jrow <= MAX_ROW_ODD,
          f"{len(slots)} slots" + (f", missing: {missing}" if missing else ""))
except Exception as e:
    check(f"parallel n={M_MAX-1} at capacity: realizable", False, f"{type(e).__name__}: {e}")

print("\n3b) ground jumper boundary (review comment 4)")
try:
    full_plan(parallel_bank(M_MAX))
    check(f"parallel n={M_MAX}: no row left for the jumper -> refused", False, "no exception raised")
except PlanningError as e:
    check(f"parallel n={M_MAX}: no row left for the jumper -> refused", True, str(e)[:60])

ok = True
for n in range(1, len(COLUMNS)):
    pl = full_plan(series_chain(n))
    slots = all_slots(pl)
    ok &= all(s in positions for s in slots) and len(slots) == len(set(slots))
check("series n=1..9: jumper slots calibrated and never collide with parts", ok)

# --- 4. MAX_ROW_ODD agrees with the calibrated coordinate file ------------------
print("\n4) MAX_ROW_ODD matches mapping.json")
board_rows = sorted({int(k[1:]) for k in positions if re.fullmatch(r"[A-J]\d+", k)})
highest_odd = max(r for r in board_rows if r % 2 == 1)
check("MAX_ROW_ODD == highest odd row in mapping.json", MAX_ROW_ODD == highest_odd,
      f"MAX_ROW_ODD={MAX_ROW_ODD}, mapping.json highest odd row={highest_odd}")

print("\n" + ("ALL PASS" if not failures else f"{len(failures)} FAILURE(S): {failures}"))
sys.exit(1 if failures else 0)
