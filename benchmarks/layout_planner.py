"""
layout_planner.py
Cognitive Labot - net-to-rail layout planner with post-placement verification.

Board model (all assumptions are in the CONFIG block below)
-----------------------------------------------------------
* 11 vertical conductor rails, numbered 1..11.
* 10 columns A..J. Column with index i (A=0) bridges rail i+1 and rail i+2.
  A two-terminal part placed in column X therefore connects exactly those two
  rails. A slot key such as "C5" means column C, row 5.
* Rows 1..28 run along the rails. Only odd rows are used (gripper clearance).
* The supply is OFF the board: the servo-trimmed adapter reaches it through
  clips. Its positive clip is on rail SUPPLY_POS_RAIL (2) and its negative clip
  is on the ground bus GR. Rail 1 / column A carry no load. The supply is
  still given the notional slot A1 so the rest of the software (probe logic,
  UI) keeps working; the robot never picks or places it.
* Ground jumper: one wire with two ends parked at GR1 and GR3. To ground rail
  k, one end goes to GR<r> and the other to slot <col><r>, where <col> is the
  column whose RIGHT-hand rail is k. (This is the only reading consistent with
  every physical build so far: e.g. series R1..R4 in B..E grounded at E11.)
  The hardware has MAX_GROUND_JUMPERS = 1 such wire.

What changed after the IEEE Access review (Access-2026-48661, comments 1 and 4)
-------------------------------------------------------------------------------
The old "net-walking" planner decided columns from neighbouring parts ("same
nets as the previous part -> parallel, shares one net -> series"). That rule
built R1||(R2+R3), ladders and (R1+R2)||(R3+R4) as different circuits, and
nothing checked the result. The ground jumper was placed at anchor_row+2 and
could land on row 29, which does not exist.

This planner instead:
  1. assigns every electrical net to a rail (ground may use the GR bus via the
     jumper), by exhaustive backtracking search over column choices;
  2. REFUSES the circuit (PlanningError) when no assignment exists - a circuit
     is either built exactly as drawn or not built at all;
  3. allocates rows for parts AND the ground jumper inside the calibrated grid;
  4. re-derives the electrical nodes from the physical plan alone (rails +
     jumper + supply clips, union-find) and compares them with the netlist
     (verify_plan). Any mismatch raises PlanningError.

Which circuits fit this board?
  Without rail-to-rail jumpers, every net is one rail and each part joins two
  NEIGHBOURING rails. So each net can touch at most two other nets, and the
  supply's positive rail has only one usable neighbour. In practice the board
  builds "a chain of parallel banks from the positive rail to ground"
  (series chains, parallel banks, R1 + (R2||R3), (R1||R2) + R3 + ...).
  Ladders, R1||(R2+R3) and bridge networks need rail-to-rail jumpers and are
  refused with an explanation. See benchmarks/test_planner_topologies.py.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

# ----------------------------------------------------------------------------
# CONFIG - physical board model. Change here, nowhere else.
# ----------------------------------------------------------------------------
COLUMNS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]
N_RAILS = len(COLUMNS) + 1          # 11
SUPPLY_POS_RAIL = 2                 # positive supply clip
RESERVED_RAILS = {1}                # rail 1 / column A carry no load
SOURCE_SLOT = "A1"                  # notional slot for the off-board supply
ROW_STEP = 2
FIRST_PART_ROW = 3                  # row 1 is the notional supply row
MAX_ROW_ODD = 27                    # highest odd row calibrated in mapping.json
GR_PARK_ROWS = {1, 3}               # ground-jumper ends are parked at GR1, GR3
MAX_GROUND_JUMPERS = 1              # physical jumper wires available
SEARCH_NODE_LIMIT = 200_000         # safety bound on the backtracking search

SOURCE_PREFIXES = ("BT", "VK", "V", "SOURCE", "BAT")
GROUND_NET_NAMES = {"GND", "GROUND", "0", "EARTH", "GR", "COMMON"}


class PlanningError(Exception):
    """Raised when no physically correct plan exists. The build must abort."""


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def _is_ground_symbol(ref: str, ctype: str = "") -> bool:
    return str(ref).upper().startswith("GND") or str(ctype).upper() == "GND"


def _is_source(ref: str, ctype: str = "") -> bool:
    r, t = str(ref).upper(), str(ctype).upper()
    return r.startswith(SOURCE_PREFIXES) or t in ("V", "BT", "VK")


def _pin_map(nets: Dict) -> Dict[str, Dict[str, str]]:
    """{ref: {pin: net}}"""
    pm: Dict[str, Dict[str, str]] = {}
    for net, nodes in (nets or {}).items():
        for node in nodes or []:
            ref = (node or {}).get("ref")
            if ref:
                pm.setdefault(ref, {})[str(node.get("pin", ""))] = net
    return pm


def column_rails(col_index: int) -> Tuple[int, int]:
    return col_index + 1, col_index + 2


def jumper_column_for_rail(rail: int) -> int:
    """Column index whose right-hand rail is `rail`."""
    return rail - 2


def _row_of(slot: str) -> Optional[int]:
    m = re.search(r"(\d+)$", str(slot))
    return int(m.group(1)) if m else None


def _col_of(slot: str) -> str:
    return re.sub(r"\d+$", "", str(slot)).upper()


# ----------------------------------------------------------------------------
# Netlist interpretation
# ----------------------------------------------------------------------------
def describe_circuit(parsed_netlist: Dict) -> Dict:
    """Split a netlist into supply, ground net and two-terminal parts.

    Raises PlanningError if the netlist cannot be placed on this board at all
    (no single two-terminal supply, a part without exactly two distinct nets,
    ground not tied to the supply).
    """
    comps = parsed_netlist.get("components", []) or []
    nets = parsed_netlist.get("nets", {}) or {}
    pins = _pin_map(nets)

    sources = [c for c in comps if _is_source(c.get("ref", ""), c.get("type", ""))]
    parts = [c for c in comps
             if c.get("ref") and not _is_source(c["ref"], c.get("type", ""))
             and not _is_ground_symbol(c["ref"], c.get("type", ""))]

    if len(sources) != 1:
        raise PlanningError(f"The board has one supply connection; the circuit has {len(sources)} sources.")
    src = sources[0]["ref"]
    src_pins = pins.get(src, {})
    src_nets = set(src_pins.values())
    if len(src_pins) != 2 or len(src_nets) != 2:
        raise PlanningError(f"Supply {src} must have two pins on two different nets.")

    # Ground: a net with a GND symbol, else a ground-named net, else supply pin 2/'-'.
    ground = None
    for net, nodes in nets.items():
        if any(_is_ground_symbol((n or {}).get("ref", "")) for n in nodes or []):
            ground = net
            break
    if ground is None:
        for net in nets:
            u = str(net).upper()
            if u in GROUND_NET_NAMES or u.endswith("/GND"):
                ground = net
                break
    if ground is None:
        ground = src_pins.get("2") or src_pins.get("-")
    if ground not in src_nets:
        raise PlanningError(
            f"Ground net '{ground}' is not a terminal of supply {src}. The supply's negative clip is the "
            f"ground bus, so ground must be one of the supply's two nets.")
    pos = next(iter(src_nets - {ground}))

    part_nets: Dict[str, Tuple[str, str]] = {}
    for c in parts:
        ref = c["ref"]
        p = pins.get(ref, {})
        ns = sorted(set(p.values()))
        if len(p) != 2:
            raise PlanningError(f"{ref} has {len(p)} connected pins; only two-terminal parts can be placed.")
        if len(ns) != 2:
            raise PlanningError(f"Both pins of {ref} are on the same net (shorted part).")
        part_nets[ref] = (ns[0], ns[1])

    return {"source": src, "pos_net": pos, "ground_net": ground, "parts": part_nets}


# ----------------------------------------------------------------------------
# Net-to-rail search
# ----------------------------------------------------------------------------
def _search_assignment(circ: Dict, n_rails: int, max_jumpers: int) -> Optional[Dict]:
    pos, gnd, parts = circ["pos_net"], circ["ground_net"], circ["parts"]
    usable = [r for r in range(1, n_rails + 1) if r not in RESERVED_RAILS]
    usable_set = set(usable)
    n_cols = n_rails - 1

    # Order parts breadth-first from the positive net so each choice is constrained.
    order: List[str] = []
    known = {pos}  # only nets with a fixed rail; ground gets its rail when reached
    remaining = sorted(parts, key=natural_sort_key)
    while remaining:
        nxt = next((r for r in remaining if set(parts[r]) & known), remaining[0])
        order.append(nxt)
        known |= set(parts[nxt])
        remaining.remove(nxt)

    rail_of: Dict[str, int] = {pos: SUPPLY_POS_RAIL}
    net_on_rail: Dict[int, str] = {SUPPLY_POS_RAIL: pos}
    ground_rails: List[int] = []
    col_of: Dict[str, int] = {}
    nodes = [0]

    def try_terminal(net: str, rail: int, undo: List) -> bool:
        if rail not in usable_set:
            return False
        if net == gnd:
            if rail in ground_rails:
                return True
            if rail in net_on_rail or len(ground_rails) >= max_jumpers:
                return False
            ground_rails.append(rail)
            net_on_rail[rail] = gnd
            undo.append(("g", rail))
            return True
        if net in rail_of:
            return rail_of[net] == rail
        if rail in net_on_rail:
            return False
        rail_of[net] = rail
        net_on_rail[rail] = net
        undo.append(("n", net, rail))
        return True

    def rollback(undo: List):
        for item in reversed(undo):
            if item[0] == "g":
                ground_rails.remove(item[1])
                del net_on_rail[item[1]]
            else:
                del rail_of[item[1]]
                del net_on_rail[item[2]]

    def solve(k: int) -> bool:
        nodes[0] += 1
        if nodes[0] > SEARCH_NODE_LIMIT:
            raise PlanningError("Layout search limit reached; circuit refused.")
        if k == len(order):
            return True
        ref = order[k]
        a, b = parts[ref]
        for ci in range(n_cols):
            left, right = column_rails(ci)
            for na, nb in ((a, b), (b, a)):
                undo: List = []
                if try_terminal(na, left, undo) and try_terminal(nb, right, undo):
                    col_of[ref] = ci
                    if solve(k + 1):
                        return True
                    del col_of[ref]
                rollback(undo)
        return False

    if not solve(0):
        return None
    return {"col_of": dict(col_of), "rail_of": dict(rail_of), "ground_rails": sorted(ground_rails),
            "search_nodes": nodes[0]}


def _why_unrealizable(circ: Dict) -> str:
    """Short human explanation for a refused circuit."""
    nbrs: Dict[str, Set[str]] = {}
    for a, b in circ["parts"].values():
        nbrs.setdefault(a, set()).add(b)
        nbrs.setdefault(b, set()).add(a)
    gnd, pos = circ["ground_net"], circ["pos_net"]
    for net, ns in sorted(nbrs.items()):
        limit = 1 if net == pos else 2
        others = ns - {gnd} if MAX_GROUND_JUMPERS > 1 else ns
        if net != gnd and len(others) > limit:
            where = "the supply's positive net" if net == pos else f"net {net}"
            return (f"{where} connects to {len(ns)} different nets, but a rail has only {limit} usable "
                    f"neighbour(s) on this board. Such circuits (ladders, R1||(R2+R3), bridges) need "
                    f"rail-to-rail jumpers, which the hardware does not have.")
    return "no placement connects every part to the right rails within the board's columns."


# ----------------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------------
def plan_layout(parsed_netlist: Dict, breadboard_slots: Optional[List[str]] = None,
                enforce_bounds: bool = True) -> Dict:
    """Plan a build. Returns a dict:

      placement   {ref: slot} for every part, plus the supply at SOURCE_SLOT
      jumpers     [{"ref", "gr_slot", "board_slot", "rail", "row"}]
      rails       {net: rail} (ground maps to its rail(s) as a list)
      parts_rows  number of rows used

    Raises PlanningError if the circuit cannot be built exactly as drawn.
    enforce_bounds=False lifts the board size limits (for scaling benchmarks
    only; such plans are never sent to the robot).
    """
    circ = describe_circuit(parsed_netlist)
    parts = circ["parts"]
    if not parts:
        raise PlanningError("No two-terminal parts to place.")

    n_rails = N_RAILS
    if not enforce_bounds:
        n_rails = max(N_RAILS, 2 * len(parts) + 3)
    found = _search_assignment(circ, n_rails, MAX_GROUND_JUMPERS)
    if found is None:
        raise PlanningError(f"Circuit cannot be built on this board as drawn: {_why_unrealizable(circ)}")

    col_of = found["col_of"]
    labels = COLUMNS if n_rails == N_RAILS else [f"C{i}" for i in range(n_rails - 1)]

    # Rows: one per part (left-to-right, then by ref), then one per jumper.
    placement: Dict[str, str] = {circ["source"]: SOURCE_SLOT}
    row = FIRST_PART_ROW
    for ref in sorted(parts, key=lambda r: (col_of[r], natural_sort_key(r))):
        placement[ref] = f"{labels[col_of[ref]]}{row}"
        row += ROW_STEP
    jumpers = []
    for i, rail in enumerate(found["ground_rails"], start=1):
        while row in GR_PARK_ROWS:
            row += ROW_STEP
        ci = jumper_column_for_rail(rail)
        jumpers.append({"ref": f"GND_JUMPER_{i}", "gr_slot": f"GR{row}",
                        "board_slot": f"{labels[ci]}{row}", "rail": rail, "row": row})
        row += ROW_STEP
    last_row = row - ROW_STEP

    if enforce_bounds and last_row > MAX_ROW_ODD:
        cap = (MAX_ROW_ODD - FIRST_PART_ROW) // ROW_STEP + 1
        raise PlanningError(
            f"Row exhaustion: {len(parts)} parts + {len(jumpers)} ground jumper(s) need rows up to "
            f"{last_row}, beyond the calibrated maximum {MAX_ROW_ODD}. Capacity is {cap} slots "
            f"(parts + jumpers) per build.")

    rails = {net: r for net, r in found["rail_of"].items()}
    rails[circ["ground_net"]] = found["ground_rails"]
    plan = {"placement": placement, "jumpers": jumpers, "rails": rails,
            "ground_net": circ["ground_net"], "pos_net": circ["pos_net"],
            "rows_used": last_row, "search_nodes": found["search_nodes"]}

    if enforce_bounds:
        verify_plan(parsed_netlist, plan, breadboard_slots)
    return plan


def verify_plan(parsed_netlist: Dict, plan: Dict, breadboard_slots: Optional[List[str]] = None) -> None:
    """Independent check that the physical plan connects the netlist's terminals.

    Uses only the slot keys, the jumper slots and the board model, not the
    planner's internal rail assignment. Raises PlanningError on any mismatch.
    """
    circ = describe_circuit(parsed_netlist)
    placement, jumpers = plan["placement"], plan.get("jumpers", [])

    # 1. Slots: unique, inside the grid, calibrated, not in reserved columns.
    slots = [s for r, s in placement.items() if r != circ["source"]]
    for j in jumpers:
        slots += [j["gr_slot"], j["board_slot"]]
    if len(slots) != len(set(slots)):
        raise PlanningError("Two items share one slot.")
    reserved_cols = {COLUMNS[ci] for ci in range(len(COLUMNS)) if set(column_rails(ci)) & RESERVED_RAILS}
    for ref, s in placement.items():
        if ref == circ["source"]:
            continue
        if _col_of(s) in reserved_cols:
            raise PlanningError(f"{ref} is in reserved column {_col_of(s)}.")
    for s in slots:
        r = _row_of(s)
        if r is None or r < 1 or r > MAX_ROW_ODD or r % 2 == 0:
            raise PlanningError(f"Slot {s} is outside the usable odd rows 1..{MAX_ROW_ODD}.")
    for j in jumpers:
        if _row_of(j["gr_slot"]) in GR_PARK_ROWS:
            raise PlanningError(f"Jumper slot {j['gr_slot']} is a jumper parking position.")
        if _row_of(j["gr_slot"]) != _row_of(j["board_slot"]):
            raise PlanningError("Jumper ends must be on the same row.")
    if breadboard_slots is not None:
        valid = set(breadboard_slots)
        missing = [s for s in slots if s not in valid]
        if missing:
            raise PlanningError(f"Slots {missing} are not calibrated in mapping.json.")
    if len(jumpers) > MAX_GROUND_JUMPERS:
        raise PlanningError(f"Plan uses {len(jumpers)} ground jumpers; the hardware has {MAX_GROUND_JUMPERS}.")

    # 2. Physical connectivity: union-find over rails and the GR bus.
    parent: Dict = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    for j in jumpers:
        ci = COLUMNS.index(_col_of(j["board_slot"]))
        union(("rail", column_rails(ci)[1]), "GR")
    pos_node, gnd_node = find(("rail", SUPPLY_POS_RAIL)), find("GR")
    if pos_node == gnd_node:
        raise PlanningError("Supply positive rail is tied to the ground bus (supply short).")

    part_groups: Dict[str, Tuple] = {}
    for ref in circ["parts"]:
        s = placement.get(ref)
        if s is None:
            raise PlanningError(f"{ref} has no slot.")
        ci = COLUMNS.index(_col_of(s))
        l, r = column_rails(ci)
        gl, gr = find(("rail", l)), find(("rail", r))
        if gl == gr:
            raise PlanningError(f"{ref} would have both leads on one electrical node.")
        part_groups[ref] = (gl, gr)

    # 3. Match netlist nets to physical nodes (orientation-free propagation).
    net_to_node = {circ["pos_net"]: pos_node, circ["ground_net"]: gnd_node}
    pending = dict(circ["parts"])
    progress = True
    while pending and progress:
        progress = False
        for ref, (a, b) in list(pending.items()):
            g = set(part_groups[ref])
            ka, kb = a in net_to_node, b in net_to_node
            if ka and kb:
                if {net_to_node[a], net_to_node[b]} != g:
                    raise PlanningError(f"{ref} does not connect nets {a} and {b} on the board.")
            elif ka or kb:
                known, other = (a, b) if ka else (b, a)
                if net_to_node[known] not in g:
                    raise PlanningError(f"{ref} does not touch net {known} on the board.")
                net_to_node[other] = next(iter(g - {net_to_node[known]}))
            else:
                continue
            del pending[ref]
            progress = True
    if pending:
        raise PlanningError(f"Parts {sorted(pending)} are not connected to the supply; cannot verify.")
    nodes = list(net_to_node.values())
    if len(nodes) != len(set(nodes)):
        raise PlanningError("Two different nets would be joined on one rail.")


def generate_placement_plan(parsed_netlist: Dict, breadboard_slots: List[str] = None,
                            enforce_bounds: bool = True) -> Dict[str, str]:
    """Backward-compatible wrapper: returns only {ref: slot}. Use plan_layout() for jumpers."""
    return plan_layout(parsed_netlist, breadboard_slots, enforce_bounds)["placement"]


if __name__ == "__main__":
    demo = {
        "components": [{"ref": "V1", "value": "9V"}, {"ref": "R1", "value": "1k"},
                       {"ref": "R2", "value": "1k"}, {"ref": "R3", "value": "1k"}],
        "nets": {"VCC": [{"ref": "V1", "pin": "1"}, {"ref": "R1", "pin": "1"}],
                 "MID": [{"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "1"}, {"ref": "R3", "pin": "1"}],
                 "GND": [{"ref": "V1", "pin": "2"}, {"ref": "R2", "pin": "2"}, {"ref": "R3", "pin": "2"}]},
    }
    print(plan_layout(demo))
