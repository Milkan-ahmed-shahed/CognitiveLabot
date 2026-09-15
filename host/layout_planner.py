"""
layout_planner.py
Cognitive Labot (Phase 2 - CNC Grid Edition)

Net-Walking Graph Traversal Placement
-------------------------------------
This planner assigns breadboard slot keys (e.g., A1, B3, C5) to components
by *walking* the circuit topology via electrical nets rather than
alphabetical or component-type ordering.

Grid Model:
- Columns represent bridge components between adjacent vertical rails:
    A: Rail1–Rail2
    B: Rail2–Rail3
    C: Rail3–Rail4
    D: Rail4–Rail5
    E: Rail5–Rail6
  (Extend COLUMNS if more rail gaps exist.)
- Rows are vertical positions; we use only odd row numbers for gripper clearance:
  1, 3, 5, ... (row += 2 every placement)

Refactor Summary (Alignment Rules):
- First component starts at row 1 (no pre-increment before initial placement).
- Parallel: stay in the SAME column and move down one odd row step (A1 -> A3).
- Series: move RIGHT by EXACTLY one column and down one odd row step (A1 -> B3 -> C5).
- Discontinuous: RESET column to A (index 0) and move down one odd row step.
- Fuzzy net matching for parallel detection: ignore case and spaces in net names.

Output:
Returns a dict: { 'R1': 'A1', 'R2': 'B3', 'R3': 'C5', ... }

The robot_controller will translate slot keys into XYZ using mapping.json.
"""

from typing import Dict, List, Set
import re

# Configuration
COLUMNS = ["A", "B", "C", "D", "E","F","G","H","I","J"]      # Extend if more horizontal rail bridges exist
ROW_STEP = 2
MAX_ROW_ODD = 27                         # Highest odd row calibrated in mapping.json (1,3,5,...,27)


class PlanningError(Exception):
    """Raised when the planner cannot emit a physically realizable plan.

    Raised rather than degraded, so that the spatial validation stage aborts
    before any MOVE command can be issued. See Sec. VIII-B, stage 5.
    """


# ---------------------------------------------------------------------
# Helper Builders
# ---------------------------------------------------------------------
def _build_comp_to_nets(parsed_netlist: Dict) -> Dict[str, Set[str]]:
    comp_to_nets: Dict[str, Set[str]] = {}
    for net_name, nodes in (parsed_netlist.get("nets", {}) or {}).items():
        for node in nodes:
            ref = node.get("ref")
            if not ref:
                continue
            comp_to_nets.setdefault(ref, set()).add(net_name)
    return comp_to_nets
    
def natural_sort_key(s):
    """Sorts strings naturally so R1_A comes before R2."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', str(s))]

def _build_net_to_comps(comp_to_nets: Dict[str, Set[str]]) -> Dict[str, Set[str]]:
    net_to_comps: Dict[str, Set[str]] = {}
    for comp, nets in comp_to_nets.items():
        for n in nets:
            net_to_comps.setdefault(n, set()).add(comp)
    return net_to_comps


def _is_two_terminal(ref: str, comp_to_nets: Dict[str, Set[str]]) -> bool:
    return len(comp_to_nets.get(ref, set())) == 2


def _pick_start_component(components: List[Dict], comp_to_nets: Dict[str, Set[str]]) -> str:
    """Prefer BT* or V* two‑terminal; fallback to first two‑terminal; else first component."""
    for c in components:
        ref = c.get("ref", "")
        if ref.upper().startswith(("BT", "V")) and _is_two_terminal(ref, comp_to_nets):
            return ref
    for c in components:
        ref = c.get("ref", "")
        if _is_two_terminal(ref, comp_to_nets):
            return ref
    return components[0]["ref"] if components else ""


# ---------------------------------------------------------------------
# Net name normalization and relationship determination
# ---------------------------------------------------------------------
def _normalize_net_name(name: str) -> str:
    """Normalize net name for fuzzy matching: lower-case and strip spaces."""
    return (name or "").replace(" ", "").lower()


def _normalize_net_set(nets: Set[str]) -> Set[str]:
    return {_normalize_net_name(n) for n in (nets or set())}


def _is_parallel(prev_nets: Set[str], candidate_nets: Set[str]) -> bool:
    """
    Parallel if the candidate's net set matches the previous component exactly (both two-terminal),
    using fuzzy net-name matching to ignore case and spaces.
    """
    if len(prev_nets) != 2 or len(candidate_nets) != 2:
        return False
    return _normalize_net_set(prev_nets) == _normalize_net_set(candidate_nets)


def _is_series(active_frontier_nets: Set[str], candidate_nets: Set[str]) -> bool:
    """Series if candidate shares at least one net with active_frontier_nets (exact names)."""
    return len(candidate_nets & active_frontier_nets) >= 1


# ---------------------------------------------------------------------
# Main Planner
# ---------------------------------------------------------------------
def generate_placement_plan(parsed_netlist: Dict, breadboard_slots: List[str] = None, enforce_bounds: bool = True) -> Dict[str, str]:
    """
    Perform the Net-Walking placement with strict alignment rules and return mapping {component_ref: slot_key}.

    Alignment rules applied:
      - Start at row 1 (no pre-increment).
      - Parallel: same column, then row += ROW_STEP.
        * EXCEPTION: If previous component is a Source (BT/V), force SERIES move (col+=1) to prevent shorting.
      - Series: column += 1, then row += ROW_STEP.
      - Discontinuous: column = 0 ('A'), then row += ROW_STEP.

    Parameters:
      enforce_bounds: If True, raises PlanningError on column overflow or row exhaustion.
                      If False, allows unbounded synthetic scaling sweeps.
    """
    raw_components = parsed_netlist.get("components", []) or []
    
    # --- FIX 1: Filter out Ground symbols ---
    # We only want to place physical components, not the ground reference symbol.
    components = [
        c for c in raw_components 
        if not (str(c.get("ref", "")).upper().startswith("GND") or str(c.get("type", "")).upper() == "GND")
    ]
    # ------------------------------------------

    if not components:
        print("⚠️ No components found (or all were GND); returning empty plan.")
        return {}

    # Sort naturally so lower-numbered components (R1_A) are placed before R2!
    original_order = sorted([c.get("ref") for c in components if c.get("ref")], key=natural_sort_key)

    comp_to_nets = _build_comp_to_nets(parsed_netlist)
    _ = _build_net_to_comps(comp_to_nets)  # validation pass

    start_ref = _pick_start_component(components, comp_to_nets)
    if not start_ref:
        print("⚠️ Could not determine a starting component.")
        return {}

    # Initial placement state
    placement: Dict[str, str] = {}
    current_col_index = 0  # Start at 'A'
    current_row = 1        # Start at row 1
    previous_ref = start_ref
    previous_nets = set(comp_to_nets.get(previous_ref, set()))
    active_frontier_nets: Set[str] = set(previous_nets)  # Cursor nets

    # Place start component (A1)
    placement[start_ref] = f"{COLUMNS[current_col_index]}{current_row}"

    # Unplaced set (maintain order using list for deterministic selection)
    unplaced = [ref for ref in original_order if ref != start_ref]

    # Traversal loop
    while unplaced:
        candidate_ref = None
        candidate_nets: Set[str] = set()
        candidate_type = None  # 'parallel' | 'series' | 'discontinuous'

        # PRIORITY 1: Parallel (same nets as previous, fuzzy match)
        for ref in unplaced:
            nets = comp_to_nets.get(ref, set())
            if _is_parallel(previous_nets, nets):
                candidate_ref = ref
                candidate_nets = nets
                candidate_type = "parallel"
                break

        # PRIORITY 2: Series (shares at least one net with active_frontier_nets)
        if candidate_ref is None:
            for ref in unplaced:
                nets = comp_to_nets.get(ref, set())
                if _is_series(active_frontier_nets, nets):
                    candidate_ref = ref
                    candidate_nets = nets
                    candidate_type = "series"
                    break

        # PRIORITY 3: Discontinuous (no connection found) – pick first remaining
        if candidate_ref is None:
            candidate_ref = unplaced[0]
            candidate_nets = comp_to_nets.get(candidate_ref, set())
            candidate_type = "discontinuous"

        # --- FIX 2: Source Safety Rule ---
        # Never place a Load in parallel physically with a Source (Battery/Voltage).
        # This prevents A1 (Bat) and A3 (Res) from shorting Rail 1 to Rail 2.
        is_previous_source = str(previous_ref).upper().startswith(("V", "BT", "SOURCE", "BAT"))
        
        if candidate_type == "parallel" and is_previous_source:
            # Force it to behave like "series" (move right) to avoid shorting the source
            candidate_type = "series_forced"
        # ---------------------------------

        # Column decision per strict rules
        if candidate_type == "parallel":
            target_col_index = current_col_index  # stay in same column
        elif candidate_type in ("series", "series_forced"):
            target_col_index = current_col_index + 1  # step right by exactly 1
        else:  # discontinuous
            target_col_index = 0  # reset to column A

        # Column overflow is NOT clamped: a clamped component no longer bridges the
        # intended rail pair, so the plan would be electrically wrong rather than
        # merely suboptimal. Reject it instead when enforcing bounds.
        if target_col_index >= len(COLUMNS):
            if enforce_bounds:
                raise PlanningError(
                    f"Column overflow: series chain needs column index {target_col_index} "
                    f"for '{candidate_ref}' but the board provides only {len(COLUMNS)} "
                    f"({COLUMNS[0]}-{COLUMNS[-1]}). A chain longer than {len(COLUMNS)} "
                    f"components cannot be realized without multi-row folding."
                )
        if target_col_index < 0:
            target_col_index = 0

        # Move down one odd row step AFTER deciding placement (first comp stayed at row 1)
        current_row += ROW_STEP

        # Row overflow is NOT placed: mapping.json holds no coordinate for it, so the
        # orchestrator could not reach the slot. Reject the plan here when enforcing bounds.
        if current_row > MAX_ROW_ODD:
            if enforce_bounds:
                raise PlanningError(
                    f"Row exhaustion: '{candidate_ref}' would be assigned row {current_row}, "
                    f"beyond the calibrated maximum of {MAX_ROW_ODD}. The traversal consumes "
                    f"one row per component, so a single plan is limited to "
                    f"{(MAX_ROW_ODD + 1) // ROW_STEP} components."
                )

        # Assign slot and advance state
        col_label = COLUMNS[target_col_index] if target_col_index < len(COLUMNS) else f"COL_{target_col_index}"
        slot_key = f"{col_label}{current_row}"
        placement[candidate_ref] = slot_key

        previous_ref = candidate_ref
        previous_nets = set(candidate_nets)

        # Advance frontier for series/discontinuous; keep for parallel (unless forced series)
        if candidate_type in ("series", "series_forced", "discontinuous"):
            active_frontier_nets = set(candidate_nets)

        # Update current column to the chosen target
        current_col_index = target_col_index

        # Remove candidate from unplaced
        unplaced.remove(candidate_ref)

    # Spatial-realizability validation: reject if mapping.json was supplied and any slot is missing
    if breadboard_slots is not None:
        valid_set = set(breadboard_slots)
        missing = [s for s in placement.values() if s not in valid_set]
        if missing:
            raise PlanningError(
                f"Generated slots {missing} are not in the calibrated slot list (mapping.json). "
                f"Board cannot physically realise this layout."
            )

    print("[OK] Net-Walking placement complete.")
    for ref, slot in placement.items():
        print(f"  {ref} -> {slot}")

    return placement



# ---------------------------------------------------------------------
# Self-Test Example
# ---------------------------------------------------------------------
if __name__ == "__main__":
    # Mock netlist illustrating mixed parallel and series traversal.
    mock_netlist = {
        "components": [
            {"ref": "V1", "value": "9V"},     # Start (BT/V preferred)
            {"ref": "R1", "value": "1k"},     # Shares net with V1 -> series
            {"ref": "R2", "value": "1k"},     # Parallel to R1 (same nets, case/space-insensitive)
            {"ref": "R3", "value": "1k"},     # Series continuation
            {"ref": "R4", "value": "4.7k"},   # Series continuation
            {"ref": "C1", "value": "10uF"},   # Discontinuous block (if nets isolated)
        ],
        "nets": {
            # V1 and R1 share N1 & N2 (two-terminal each)
            "N1": [{"ref": "V1", "pin": "1"}, {"ref": "R1", "pin": "1"}],
            "N2": [{"ref": "V1", "pin": "2"}, {"ref": "R1", "pin": "2"}, {"ref": "R2", "pin": "2"}],
            # Parallel test: allow fuzzy matching (e.g., ' n1 ' equals 'N1')
            " n1 ": [{"ref": "R2", "pin": "1"}],
            # Series chain: R3 shares one net with R2 (simulate)
            "N3": [{"ref": "R2", "pin": "1"}, {"ref": "R3", "pin": "1"}],
            "N4": [{"ref": "R3", "pin": "2"}, {"ref": "R4", "pin": "1"}],
            "N5": [{"ref": "R4", "pin": "2"}],
            # Discontinuous component C1 (isolated nets)
            "N6": [{"ref": "C1", "pin": "1"}],
            "N7": [{"ref": "C1", "pin": "2"}],
        },
    }

    # Universe of valid slots (optional validation)
    slot_universe = [f"{col}{row}" for col in COLUMNS for row in range(1, MAX_ROW_ODD + 1, ROW_STEP)]

    plan = generate_placement_plan(mock_netlist, slot_universe)
    print("Final Plan:", plan)
