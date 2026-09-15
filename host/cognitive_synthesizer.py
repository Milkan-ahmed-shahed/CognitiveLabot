"""
cognitive_synthesizer.py
------------------------
Cognitive Synthesis Engine for Cognitive Labot.
Upgraded to support:
 - Arbitrary Series/Parallel combinations (e.g. 10k + 3k = 13k)
 - E24 Standard Value validation
 - Nearest Neighbor substitution
 - Interactive confirmation flow
"""

from __future__ import annotations
from typing import Dict, List, Tuple, Optional, Set
import re
import math
from collections import defaultdict

# ---------------- Constants ----------------
_OHM_SUFFIX = { "R": 1.0, "OHM": 1.0, "K": 1e3, "KOHM": 1e3, "M": 1e6, "MOHM": 1e6 }
E24_BASE = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]

# ---------------- Value Parsing ----------------
def _norm(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).lower()

def _parse_ohms(value: str) -> Optional[float]:
    v = _norm(value)
    if not v: return None
    # 4k7 format
    m = re.match(r"^(\d+)([kKmMrR])(\d+)$", v)
    if m:
        a, suf, b = float(m.group(1)), m.group(2).upper(), float(m.group(3))
        mult = _OHM_SUFFIX.get(suf, 1.0)
        return (a + b / (10 ** len(m.group(3)))) * mult
    # Standard format
    m = re.match(r"^([0-9]*\.?[0-9]+)([a-z]+)?$", v)
    if not m: return None
    num = float(m.group(1))
    suf = (m.group(2) or "").upper().replace("OHMS", "OHM")
    if suf in _OHM_SUFFIX: return num * _OHM_SUFFIX[suf]
    if not suf: return num
    return None

def _format_ohms(ohms: float) -> str:
    if ohms >= 1e6: return f"{round(ohms/1e6, 2):g}M"
    if ohms >= 1e3: return f"{round(ohms/1e3, 2):g}k"
    return f"{round(ohms, 2):g}"

# ---------------- Analysis Helpers ----------------
def _is_e24(ohms: float) -> bool:
    if ohms <= 0: return False
    exponent = math.floor(math.log10(ohms))
    mantissa = round(ohms / (10**exponent), 2)
    return mantissa in E24_BASE

def _get_inventory_resistors(inventory: Dict) -> List[Tuple[str, float, int]]:
    """Returns list of (value_str, ohms, count)"""
    resistors = []
    for meta in (inventory or {}).values():
        if meta.get("type") == "R" and int(meta.get("count", 0)) > 0:
            val_str = str(meta.get("value", ""))
            ohms = _parse_ohms(val_str)
            if ohms:
                resistors.append((val_str, ohms, int(meta["count"])))
    return resistors

def _find_combination(target: float, pool: List[Tuple[str, float, int]]) -> Optional[Dict]:
    """
    Finds best 2-component combination (Series/Parallel).
    Returns dict description or None.
    """
    best_combo = None
    min_error = 1e9

    # Limit pool size for performance if needed, but for inventory trays it's small.
    # Convert to list of available values (expand counts? No, just track usage).
    # Simple O(N^2) scan.
    
    vals = [p for p in pool] # (str, ohm, count)
    
    for i in range(len(vals)):
        v1_str, v1, c1 = vals[i]
        for j in range(i, len(vals)):
            v2_str, v2, c2 = vals[j]
            
            # Check availability
            if i == j and c1 < 2: continue
            
            # Series
            series_val = v1 + v2
            err_s = abs(series_val - target)
            if err_s < min_error:
                min_error = err_s
                best_combo = {"mode": "series", "parts": [v1_str, v2_str], "val": series_val, "err": err_s}

            # Parallel
            para_val = (v1 * v2) / (v1 + v2)
            err_p = abs(para_val - target)
            if err_p < min_error:
                min_error = err_p
                best_combo = {"mode": "parallel", "parts": [v1_str, v2_str], "val": para_val, "err": err_p}

    # Acceptance threshold (e.g., within 5%)
    if best_combo and (best_combo['err'] / target) < 0.05:
        return best_combo
    return None

def _find_closest_substitute(target: float, pool: List[Tuple[str, float, int]]) -> Optional[Tuple[str, float]]:
    best_val = None
    best_diff = 1e9
    for v_str, ohms, _ in pool:
        diff = abs(ohms - target)
        if diff < best_diff:
            best_diff = diff
            best_val = (v_str, ohms)
    return best_val

# ---------------- Netlist Modifiers ----------------
def _remove_component(nets, ref):
    for n in nets:
        nets[n] = [node for node in nets[n] if node.get("ref") != ref]

def _inject_combination(nets, comps, original_ref, mode, part_vals, original_nets):
    # Remove original
    _remove_component(nets, original_ref)
    
    # Create new refs
    ref_a, ref_b = f"{original_ref}_A", f"{original_ref}_B"
    comps.append({"ref": ref_a, "value": part_vals[0]})
    comps.append({"ref": ref_b, "value": part_vals[1]})
    
    n1, n2 = original_nets
    if mode == "series":
        mid_net = f"NET_{original_ref}_MID"
        nets.setdefault(n1, []).append({"ref": ref_a, "pin": "1"})
        nets.setdefault(mid_net, []).append({"ref": ref_a, "pin": "2"})
        nets.setdefault(mid_net, []).append({"ref": ref_b, "pin": "1"})
        nets.setdefault(n2, []).append({"ref": ref_b, "pin": "2"})
    else: # Parallel
        nets.setdefault(n1, []).append({"ref": ref_a, "pin": "1"})
        nets.setdefault(n2, []).append({"ref": ref_a, "pin": "2"})
        nets.setdefault(n1, []).append({"ref": ref_b, "pin": "1"})
        nets.setdefault(n2, []).append({"ref": ref_b, "pin": "2"})

# ---------------- Main API ----------------
def synthesize_missing_components(parsed_netlist: Dict, inventory: Dict, apply_fixes: bool = False) -> Tuple[Dict, Dict]:
    """
    Analyzes netlist for missing/non-standard components.
    If apply_fixes=False, returns 'confirmation_needed' status with alerts.
    If apply_fixes=True, applies best synthesis/substitution and returns new netlist.
    """
    netlist = dict(parsed_netlist) # Shallow copy
    comps = list(netlist.get("components", []))
    nets = dict(netlist.get("nets", {}))
    
    available_resistors = _get_inventory_resistors(inventory) # List of (str, float, count)
    
    alerts = []
    modifications = [] # To apply if apply_fixes is True

    # 1. Analyze
    for c in comps:
        ref = c.get("ref", "")
        val_str = str(c.get("value", ""))
        
        if not ref.startswith("R"): continue # Only resistors for now
        
        target_ohms = _parse_ohms(val_str)
        if target_ohms is None: continue

        # Check if we have exact match
        exact_match = any(abs(r[1] - target_ohms) < 0.1 for r in available_resistors)
        if exact_match: continue # We have it, no synthesis needed

        # Not found. Analyze why.
        is_std = _is_e24(target_ohms)
        
        # Try Combination
        combo = _find_combination(target_ohms, available_resistors)
        
        # Try Closest Single Substitute
        sub = _find_closest_substitute(target_ohms, available_resistors)
        
        issue = {
            "ref": ref,
            "value": val_str,
            "is_standard": is_std,
            "proposal": None
        }

        if combo:
            issue["type"] = "synthesis"
            issue["msg"] = f"{val_str} is missing. Combine {combo['parts'][0]} + {combo['parts'][1]} in {combo['mode']}?"
            issue["action"] = combo
        elif sub:
            issue["type"] = "substitution"
            msg_prefix = f"{val_str} is non-standard." if not is_std else f"{val_str} is missing."
            issue["msg"] = f"{msg_prefix} Use closest available: {sub[0]}?"
            issue["action"] = {"mode": "substitute", "val": sub[0]}
        else:
            issue["type"] = "missing"
            issue["msg"] = f"Sorry, we do not have {val_str} and cannot synthesize it."
            issue["action"] = None

        alerts.append(issue)
        modifications.append(issue)

    # 2. Decision
    if not alerts:
        return netlist, {"status": "ok", "msg": "All components available."}

    if not apply_fixes:
        # Return alerts to UI
        return netlist, {"status": "confirmation_needed", "alerts": alerts}

    # 3. Apply Fixes (Rewriting Netlist)
    new_comps = [c for c in comps if not any(mod['ref'] == c['ref'] for mod in modifications)]
    
    report_lines = []
    
    for mod in modifications:
        action = mod["action"]
        if not action: continue # Can't fix
        
        # Get terminal nets for this component
        n1, n2 = None, None
        for n_name, nodes in nets.items():
            for node in nodes:
                if node['ref'] == mod['ref']:
                    if str(node['pin']) == "1": n1 = n_name
                    if str(node['pin']) == "2": n2 = n_name
        
        if not n1 or not n2: continue

        if action["mode"] in ["series", "parallel"]:
            _inject_combination(nets, new_comps, mod['ref'], action['mode'], action['parts'], (n1, n2))
            report_lines.append(f"Synthesized {mod['ref']} ({mod['value']}) -> {action['parts'][0]} + {action['parts'][1]}")
        
        elif action["mode"] == "substitute":
            _remove_component(nets, mod['ref'])
            new_comps.append({"ref": mod['ref'], "value": action['val']})
            # Re-add to nets (just value change really)
            nets[n1].append({"ref": mod['ref'], "pin": "1"})
            nets[n2].append({"ref": mod['ref'], "pin": "2"})
            report_lines.append(f"Substituted {mod['ref']} ({mod['value']}) -> {action['val']}")

    netlist["components"] = new_comps
    netlist["nets"] = nets
    
    return netlist, {"status": "ok", "msg": " | ".join(report_lines)}
