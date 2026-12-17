"""Systematic planner + analyzer test over every series-parallel network.

Answers IEEE Access review comments 1 and 5 ("does the board connect the same
terminals as the netlist?", "test more than 5 circuits").

For every distinct series-parallel resistor network with 1..N_MAX resistors
(series order matters, because it decides which node sits next to the supply;
parallel order does not), plus a set of non-series-parallel networks:

  A. Analyzer: status must be OK for series-parallel networks and
     NOT_REDUCIBLE for the others, and its equivalent resistance must equal an
     exact nodal-analysis solution (rational arithmetic, no tolerance).
  B. Planner: every circuit must be either
       BUILT   - and an exact nodal analysis of the PHYSICAL board (rails,
                 ground bus, jumper, supply clips derived from the slot keys
                 only) gives the same voltage across every resistor as the
                 schematic, or
       REFUSED - and an independent exhaustive search over all net-to-rail
                 assignments confirms that no placement exists on this board.
     Anything else (built wrong, or refused although placeable) is a FAIL.

Pure Python, no hardware.  Usage:  python test_planner_topologies.py [N_MAX]
"""
import itertools
import os
import sys
import time
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host"))

import circuit_analyzer  # noqa: E402
import layout_planner as lp  # noqa: E402

N_MAX = int(sys.argv[1]) if len(sys.argv) > 1 else 6
R_VALUES = [100, 220, 330, 470, 680, 1000, 1500, 2200]  # distinct, so swapped parts are detectable


# ---------------------------------------------------------------- generation
def sp_trees(n):
    """All SP trees with n leaves. Series children ordered, parallel unordered."""
    out = set()
    if n == 1:
        return {"R"}
    for k in range(1, n):
        for a in sp_trees(k):
            for b in sp_trees(n - k):
                out.add(_canon(("S", [a, b])))
                out.add(_canon(("P", [a, b])))
    return out


def _canon(t):
    if t == "R":
        return "R"
    op, kids = t
    flat = []
    for k in kids:
        k = k if isinstance(k, str) else k
        if isinstance(k, str) and k.startswith(op + "("):
            flat.extend(_split(k))
        else:
            flat.append(k if isinstance(k, str) else _canon(k))
    if op == "P":
        flat.sort()
    return f"{op}(" + ",".join(flat) + ")"


def _split(s):
    """Children of a canonical string 'X(a,b,...)'."""
    body, depth, cur, parts = s[2:-1], 0, "", []
    for ch in body:
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        depth += ch == "("
        depth -= ch == ")"
        cur += ch
    parts.append(cur)
    return parts


def netlist_from_tree(tree):
    comps = [{"ref": "V1", "type": "V", "value": "1V"}]
    nets = {"VCC": [{"ref": "V1", "pin": "1"}], "GND": [{"ref": "V1", "pin": "2"}]}
    counter = {"r": 0, "n": 0}

    def build(t, a, b):
        if t == "R":
            counter["r"] += 1
            ref = f"R{counter['r']}"
            comps.append({"ref": ref, "type": "R", "value": str(R_VALUES[(counter['r'] - 1) % len(R_VALUES)])})
            nets.setdefault(a, []).append({"ref": ref, "pin": "1"})
            nets.setdefault(b, []).append({"ref": ref, "pin": "2"})
            return
        kids = _split(t)
        if t[0] == "P":
            for k in kids:
                build(k, a, b)
        else:
            prev = a
            for i, k in enumerate(kids):
                if i == len(kids) - 1:
                    nxt = b
                else:
                    counter["n"] += 1
                    nxt = f"N{counter['n']}"
                build(k, prev, nxt)
                prev = nxt

    build(tree, "VCC", "GND")
    return {"components": comps, "nets": nets}


def custom(parts):
    comps = [{"ref": "V1", "type": "V", "value": "1V"}]
    nets = {"VCC": [{"ref": "V1", "pin": "1"}], "GND": [{"ref": "V1", "pin": "2"}]}
    for i, (a, b) in enumerate(parts, start=1):
        comps.append({"ref": f"R{i}", "type": "R", "value": str(R_VALUES[(i - 1) % len(R_VALUES)])})
        nets.setdefault(a, []).append({"ref": f"R{i}", "pin": "1"})
        nets.setdefault(b, []).append({"ref": f"R{i}", "pin": "2"})
    return {"components": comps, "nets": nets}


NON_SP = {
    "Wheatstone bridge": [("VCC", "a"), ("VCC", "b"), ("a", "b"), ("a", "GND"), ("b", "GND")],
    "bridge + series R": [("VCC", "x"), ("x", "a"), ("x", "b"), ("a", "b"), ("a", "GND"), ("b", "GND")],
    "K4 minus edge + load": [("VCC", "a"), ("VCC", "b"), ("a", "b"), ("a", "GND"), ("b", "GND"), ("VCC", "GND")],
}


# ---------------------------------------------------------------- exact MNA
def solve_nodes(edges, vcc, gnd):
    """edges: [(node_a, node_b, R)]; returns {node: V} with V(vcc)=1, V(gnd)=0."""
    nodes = sorted({n for a, b, _ in edges for n in (a, b)} - {vcc, gnd}, key=str)
    idx = {n: i for i, n in enumerate(nodes)}
    m = len(nodes)
    A = [[Fraction(0)] * (m + 1) for _ in range(m)]
    fixed = {vcc: Fraction(1), gnd: Fraction(0)}
    for a, b, r in edges:
        g = Fraction(1, r)
        for p, q in ((a, b), (b, a)):
            if p in idx:
                A[idx[p]][idx[p]] += g
                if q in idx:
                    A[idx[p]][idx[q]] -= g
                else:
                    A[idx[p]][m] += g * fixed[q]
    for c in range(m):  # Gauss-Jordan, exact
        piv = next((r for r in range(c, m) if A[r][c] != 0), None)
        if piv is None:
            raise ValueError("floating node")
        A[c], A[piv] = A[piv], A[c]
        for r in range(m):
            if r != c and A[r][c] != 0:
                f = A[r][c] / A[c][c]
                A[r] = [x - f * y for x, y in zip(A[r], A[c])]
    V = dict(fixed)
    for n, i in idx.items():
        V[n] = A[i][m] / A[i][i]
    return V


def schematic_edges(netlist):
    pins = lp._pin_map(netlist["nets"])
    vals = {c["ref"]: int(c["value"]) for c in netlist["components"] if c["ref"].startswith("R")}
    return [(pins[r]["1"], pins[r]["2"], vals[r]) for r in vals]


def physical_edges(netlist, plan):
    """Board-level circuit from slot keys only: rails, GR bus, jumper, clips."""
    vals = {c["ref"]: int(c["value"]) for c in netlist["components"] if c["ref"].startswith("R")}
    gr_rails = {lp.column_rails(lp.COLUMNS.index(lp._col_of(j["board_slot"])))[1] for j in plan["jumpers"]}

    def node(rail):
        return "GND" if rail in gr_rails else ("VCC" if rail == lp.SUPPLY_POS_RAIL else f"rail{rail}")

    edges = []
    for ref, r in vals.items():
        left, right = lp.column_rails(lp.COLUMNS.index(lp._col_of(plan["placement"][ref])))
        edges.append((node(left), node(right), r, ref))
    return edges


def supply_current(edges, V):
    return sum((V[a] - V[b]) / r for a, b, r in edges if a == "VCC") + \
        sum((V[b] - V[a]) / r for a, b, r in edges if b == "VCC")


# ---------------------------------------------------- independent realizability
def placeable_exhaustive(netlist):
    """Is there ANY net->rail map (one rail per net, ground via the one jumper)
    with every resistor joining neighbouring rails? Brute force, independent of
    the planner's search."""
    pins = lp._pin_map(netlist["nets"])
    parts = [(pins[r]["1"], pins[r]["2"]) for r in pins if r.startswith("R")]
    free_nets = sorted({n for p in parts for n in p} - {"VCC"})
    rails = [r for r in range(1, lp.N_RAILS + 1) if r not in lp.RESERVED_RAILS and r != lp.SUPPLY_POS_RAIL]
    for perm in itertools.permutations(rails, len(free_nets)):
        rail = dict(zip(free_nets, perm))
        rail["VCC"] = lp.SUPPLY_POS_RAIL
        if all(abs(rail[a] - rail[b]) == 1 for a, b in parts):
            if len(parts) + (1 if "GND" in free_nets else 0) <= (lp.MAX_ROW_ODD - lp.FIRST_PART_ROW) // 2 + 1:
                return True
    return False


# ---------------------------------------------------------------- run
def main():
    circuits = []
    for n in range(1, N_MAX + 1):
        for t in sorted(sp_trees(n)):
            circuits.append((t, True, netlist_from_tree(t)))
    for name, parts in NON_SP.items():
        circuits.append((name, False, custom(parts)))

    fails, built, refused = [], 0, 0
    by_size = {}
    t0 = time.perf_counter()
    for name, is_sp, nl in circuits:
        n = sum(1 for c in nl["components"] if c["ref"].startswith("R"))
        row = by_size.setdefault(n if is_sp else "non-SP", {"total": 0, "built": 0, "refused": 0})
        row["total"] += 1

        # A. analyzer vs exact nodal analysis
        an = circuit_analyzer.analyze_topology(nl)
        if is_sp:
            V = solve_nodes(schematic_edges(nl), "VCC", "GND")
            r_eq = 1 / supply_current(schematic_edges(nl), V)
            if an["status"] != circuit_analyzer.STATUS_OK:
                fails.append((name, f"analyzer status {an['status']}"))
            elif abs(Fraction(an["equivalent_value"]).limit_denominator(10**9) - r_eq) > r_eq * Fraction(1, 10**9):
                fails.append((name, f"analyzer R_eq {an['equivalent_value']} != exact {float(r_eq)}"))
        elif an["status"] != circuit_analyzer.STATUS_NOT_REDUCIBLE:
            fails.append((name, f"non-SP network got analyzer status {an['status']}"))

        # B. planner: built correctly or correctly refused
        try:
            plan = lp.plan_layout(nl)
        except lp.PlanningError as e:
            refused += 1
            row["refused"] += 1
            if placeable_exhaustive(nl):
                fails.append((name, f"refused but a placement exists ({e})"))
            continue
        built += 1
        row["built"] += 1
        sch = schematic_edges(nl)
        Vs = solve_nodes(sch, "VCC", "GND")
        phys = physical_edges(nl, plan)
        Vp = solve_nodes([(a, b, r) for a, b, r, _ in phys], "VCC", "GND")
        pins = lp._pin_map(nl["nets"])
        for a, b, r, ref in phys:
            v_phys = abs(Vp[a] - Vp[b])
            v_sch = abs(Vs[pins[ref]["1"]] - Vs[pins[ref]["2"]])
            if v_phys != v_sch:
                fails.append((name, f"{ref}: board voltage {float(v_phys):.4f} != schematic {float(v_sch):.4f}"))
                break
    dt = time.perf_counter() - t0

    print(f"{len(circuits)} distinct circuits "
          f"({len(circuits) - len(NON_SP)} series-parallel with 1..{N_MAX} resistors, {len(NON_SP)} non-series-parallel)\n")
    print(f"{'size':>8} {'circuits':>9} {'built':>7} {'refused':>8}")
    for k, v in by_size.items():
        print(f"{str(k):>8} {v['total']:>9} {v['built']:>7} {v['refused']:>8}")
    print(f"\nbuilt and electrically identical to the schematic: {built}")
    print(f"refused, and exhaustive search confirms no placement exists: {refused - sum(1 for f in fails if 'refused' in f[1])}")
    print(f"time: {dt:.1f} s")
    if fails:
        print(f"\n{len(fails)} FAILURE(S):")
        for f in fails[:30]:
            print("  ", f)
        sys.exit(1)
    print("\nALL PASS: every circuit was either built exactly as drawn or correctly refused.")


if __name__ == "__main__":
    main()
