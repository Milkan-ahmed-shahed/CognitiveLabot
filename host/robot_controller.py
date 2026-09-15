#!/usr/bin/env python3
"""
robot_controller.py (Phase 2 bridge for Cognitive Labot)

Bridges app.py to the 5-axis CNC machine using low-level primitives from cnc_control.py.
"""

import os
import json
import re
from types import SimpleNamespace
import time
from typing import Dict, Optional, Tuple, List, Set

# Low-level CNC control primitives
from cnc_control import (
    open_serial,
    init_servos,
    load_positions,       # fallback
    send_command,
    wait_until_idle,
    apply_servo_angles,
)

# TTS
from tts_controller import say

# ---------------- Configuration ----------------
DEFAULT_PORT = "/dev/ttyACM0"
DEFAULT_BAUD = 115200
DEFAULT_SPEED_XY = 10000
DEFAULT_SPEED_Z = 1500  # SAFE SPEED FOR GRAVITY
DEFAULT_PCA_ADDRESS = 0x40
DEFAULT_SERVO_FREQ = 50

# Rotation reference angles (FIXED at 150.0)
ROT_HORIZONTAL_ANGLE = 135

# Gripper action constants
GRIPPER_OPEN_ANGLE = 35.0  # open
GRIPPER_CLOSED_ANGLE = 85.0    # closed
PROBE_GRIPPER_CLOSED_ANGLE = 90.0  # Tighter grip for thin probes
GRIPPER_SETTLE_SEC = 0.6  # <-- INCREASED: Gives gripper time to clear tray friction

COMPONENT_NAMES = {
    'R': 'Resistors',
    'D': 'Diodes',
    'U': 'Integrated Circuits',
    'C': 'Capacitors',
    'BT': 'Batteries',
    'V': 'Ac voltage',
    'GND': 'Ground',
    'VK': 'Variable Voltage',
}

# Probe storage keys in mapping.json and universal probe Z height
PROBE_RED_STORAGE = "A19"
PROBE_BLACK_STORAGE = "A17"
PROBE_Z_HEIGHT = 80.0
PROBE_OFFSET_X = 0.0
PROBE_OFFSET_Y = 0.0


# Where to read mapping.json (explicit path)
MAPPING_FILE_PATH = os.path.join(os.path.expanduser("~"), "CognitiveLabot", "mapping.json")

# ---------------- Globals initialized at import ----------------
ser = None              # type: Optional[object]
pca = None                  # type: Optional[object]
positions: Dict = {}        # slot_key -> pose dict
inventory: Dict = {}        # tray_slot_key -> {type,value,count}
home_pos: Dict = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": ROT_HORIZONTAL_ANGLE, "gripper": GRIPPER_CLOSED_ANGLE}
z_up: float = 0.0
TARGET_Z_DEPTH: float = 0.0  # Remember hole depth
current_position: Dict = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": ROT_HORIZONTAL_ANGLE, "gripper": GRIPPER_CLOSED_ANGLE}

# Global placement history for Clear Board feature
PLACEMENT_HISTORY: List[Dict[str, object]] = []

# Track what components are placed (for next-circuit reset)
placed_components: List[str] = []

# Global probe locations (advanced state tracking)
RED_PROBE_LOCATION: str = PROBE_RED_STORAGE
BLACK_PROBE_LOCATION: str = PROBE_BLACK_STORAGE


class MovementError(RuntimeError):
    pass


# ---------------- Mapping helpers ----------------
def _mapping_path_candidates():
    yield MAPPING_FILE_PATH
    yield os.path.join(os.path.dirname(os.path.realpath(__file__)), "mapping.json")


def _extract_positions_dict(raw: Dict) -> Dict:
    if isinstance(raw, dict):
        if isinstance(raw.get("positions"), dict):
            return raw["positions"]
        extracted = {k: v for k, v in raw.items()
                     if isinstance(v, dict) and all(axis in v for axis in ("x", "y", "z"))}
        if extracted:
            return extracted
    return {}


def _extract_inventory_dict(raw: Dict) -> Dict:
    if isinstance(raw, dict) and isinstance(raw.get("inventory"), dict):
        return raw["inventory"]
    return {}


def _refresh_positions_and_inventory() -> Tuple[Dict, Dict]:
    global positions, inventory
    for path in _mapping_path_candidates():
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                loaded_positions = _extract_positions_dict(data)
                loaded_inventory = _extract_inventory_dict(data)
                if loaded_positions:
                    positions = loaded_positions
                if isinstance(loaded_inventory, dict):
                    inventory = loaded_inventory
                print(f"[robot_controller] Loaded positions={len(positions)} inventory={len(inventory)} from {path}")
                return positions, inventory
        except Exception as e:
            print(f"[robot_controller] Failed to read mapping from {path}: {e}")

    # Fallback via cnc_control positions only
    try:
        fallback = load_positions(None) or {}
        if isinstance(fallback, dict):
            positions = fallback
            inventory = {}
            print(f"[robot_controller] Loaded positions via fallback (count={len(positions)}); inventory unavailable.")
            return positions, inventory
    except Exception as e:
        print(f"[robot_controller] Fallback load_positions() failed: {e}")

    positions = {}
    inventory = {}
    print("[robot_controller] Positions/inventory unavailable (empty).")
    return positions, inventory


def _load_voltage_map() -> List[Dict[str, float]]:
    for path in _mapping_path_candidates():
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f) or {}
                vm = data.get("voltage_map", [])
                if isinstance(vm, list):
                    return vm
        except Exception:
            continue
    return []


# ---------------- Inventory selection helpers ----------------
def _norm(s: str) -> str:
    return "".join((s or "").split()).lower()


def _ref_prefix(ref: str) -> str:
    letters = "".join([c for c in (ref or "") if c.isalpha()])
    return letters.upper()


def _find_inventory_pick_slot(comp_type: str, value: str) -> Optional[str]:
    t = (comp_type or "").strip().upper()
    v = _norm(value)

    best = None
    for slot, meta in (inventory or {}).items():
        if not isinstance(meta, dict):
            continue
        if str(meta.get("type", "")).strip().upper() != t:
            continue
        if _norm(str(meta.get("value", ""))) != v:
            continue
        try:
            if int(meta.get("count", 0)) <= 0:
                continue
        except Exception:
            continue
        if best is None or str(slot) < str(best):
            best = slot
    return best


# ---------------- VK interpolation ----------------
def interpolate_voltage_angle(target_v: float, voltage_map: List[Dict]) -> float:
    if not voltage_map:
        return 150.0

    pts: List[Tuple[float, float]] = []
    for p in voltage_map:
        try:
            pts.append((float(p.get("v")), float(p.get("a"))))
        except Exception:
            continue

    if not pts:
        return 150.0

    pts.sort(key=lambda t: t[0])

    if target_v <= pts[0][0]:
        return float(pts[0][1])
    if target_v >= pts[-1][0]:
        return float(pts[-1][1])

    v_pts = [p[0] for p in pts]
    a_pts = [p[1] for p in pts]

    if len(pts) < 4:
        import numpy as np
        return float(np.interp(target_v, v_pts, a_pts))

    from scipy.interpolate import CubicSpline
    cs = CubicSpline(v_pts, a_pts)
    return float(cs(target_v))


def _parse_voltage_value(value_str: str) -> Optional[float]:
    try:
        s = "".join([ch for ch in str(value_str) if (ch.isdigit() or ch in ".-")])
        if not s or s in (".", "-", "-."):
            return None
        return float(s)
    except Exception:
        return None


# ---------------- Motion helpers ----------------
def _mk_args():
    return SimpleNamespace(
        port=DEFAULT_PORT,
        baud=DEFAULT_BAUD,
        pca_address=DEFAULT_PCA_ADDRESS,
        servo_freq=DEFAULT_SERVO_FREQ,
    )


def _ensure_ack_or_busy(lines):
    if any(line.startswith("ACK") for line in lines):
        return True
    if any("BUSY" in line for line in lines):
        return True
    return False


def _move_z_rel(dz: int) -> None:
    if dz == 0:
        return
        
    # Apply the / 2 hack for the Z-axis distance and speed
    send_dz = int(round(dz / 2.0))
    send_speed = int(DEFAULT_SPEED_Z / 2)
    
    lines = send_command(ser, f"MOVE Z{send_dz} S{send_speed}\n")
    if not _ensure_ack_or_busy(lines):
        raise MovementError(f"Z move failed: {lines[0] if lines else 'NO RESPONSE'}")
    wait_until_idle(ser, axis="Z")


def _move_xy_rel(dx: int, dy: int) -> None:
    if dx == 0 and dy == 0:
        return
    # Apply the / 2 hack here for automated pick/place!
    lines = send_command(ser, f"MOVE X{int(dx / 2.0)} Y{int(dy / 2.0)} S{int(DEFAULT_SPEED_XY / 2)}\n")
    if not _ensure_ack_or_busy(lines):
        raise MovementError(f"XY move failed: {lines[0] if lines else 'NO RESPONSE'}")
    wait_until_idle(ser, axis="XY")


def _print_dynamic_pos() -> None:
    print(f"[ROBOT] [DYNAMIC POS] X:{current_position.get('x', 0):.1f} | Y:{current_position.get('y', 0):.1f} | Z:{current_position.get('z', 0):.1f} | Rot:{current_position.get('rotation', 0):.1f} | Grip:{current_position.get('gripper', 0):.1f}")

def _apply_rotation_gripper(rotation_deg: float, gripper_deg: float) -> None:
    apply_servo_angles(pca, float(rotation_deg), float(gripper_deg))
    current_position["rotation"] = float(rotation_deg)
    current_position["gripper"] = float(gripper_deg)
    _print_dynamic_pos()


def _coerce_pose(pose_in: Dict) -> Dict:
    res = {
        "x": float(pose_in.get("x", 0.0)),
        "y": float(pose_in.get("y", 0.0)),
        "z": float(pose_in.get("z", 0.0)),
        "rotation": float(pose_in.get("rotation", ROT_HORIZONTAL_ANGLE)),
        "gripper": float(pose_in.get("gripper", GRIPPER_CLOSED_ANGLE)),
    }
    if pose_in.get("is_probe"):
        res["is_probe"] = True
    return res


def _slot_pose(slot_key: str) -> Optional[Dict]:
    if not slot_key:
        return None
    return positions.get(slot_key)


def _parse_slot_row(slot_key: str) -> Optional[int]:
    try:
        digits = "".join([c for c in str(slot_key) if c.isdigit()])
        return int(digits) if digits else None
    except Exception:
        return None


# ---------------- Choreography (ABSOLUTE MATH LOCK) ----------------
def perform_pick(pick_pose: Dict, is_probe: bool = False) -> None:
    p = _coerce_pose(pick_pose)
    if is_probe or p.get("is_probe"):
        p["z"] = PROBE_Z_HEIGHT
        p["x"] += PROBE_OFFSET_X
        p["y"] = p.get("y", 0) + PROBE_OFFSET_Y
        closed_angle = PROBE_GRIPPER_CLOSED_ANGLE
    else:
        closed_angle = GRIPPER_CLOSED_ANGLE
    
    # Absolute Int Lock for XY
    t_x = int(round(p["x"]))
    t_y = int(round(p["y"]))
    c_x = int(round(current_position["x"]))
    c_y = int(round(current_position["y"]))
    _move_xy_rel(t_x - c_x, t_y - c_y)
    current_position["x"] = float(t_x)
    current_position["y"] = float(t_y)
    _print_dynamic_pos()
    
    _apply_rotation_gripper(p["rotation"], GRIPPER_OPEN_ANGLE)
    time.sleep(0.1)
    
    # Absolute Int Lock for Z down
    t_z = int(round(p["z"]))
    c_z = int(round(current_position["z"]))
    _move_z_rel(t_z - c_z)
    current_position["z"] = float(t_z)
    _print_dynamic_pos()
    
    _apply_rotation_gripper(p["rotation"], closed_angle)
    time.sleep(GRIPPER_SETTLE_SEC)
    
    # Absolute Int Lock for Z up
    t_z_up = int(round(z_up))
    c_z2 = int(round(current_position["z"]))
    _move_z_rel(t_z_up - c_z2)
    current_position["z"] = float(t_z_up)
    _print_dynamic_pos()
    time.sleep(0.1)


def perform_place(place_pose: Dict, is_probe: bool = False) -> None:
    d = _coerce_pose(place_pose)
    if is_probe or d.get("is_probe"):
        d["z"] = PROBE_Z_HEIGHT
        d["x"] += PROBE_OFFSET_X
        d["y"] = d.get("y", 0) + PROBE_OFFSET_Y
        closed_angle = PROBE_GRIPPER_CLOSED_ANGLE
    else:
        closed_angle = GRIPPER_CLOSED_ANGLE
    
    # Absolute Int Lock for XY
    t_x = int(round(d["x"]))
    t_y = int(round(d["y"]))
    c_x = int(round(current_position["x"]))
    c_y = int(round(current_position["y"]))
    _move_xy_rel(t_x - c_x, t_y - c_y)
    current_position["x"] = float(t_x)
    current_position["y"] = float(t_y)
    _print_dynamic_pos()
    
    _apply_rotation_gripper(d["rotation"], closed_angle)
    
    # Absolute Int Lock for Z down
    t_z = int(round(d["z"]))
    c_z = int(round(current_position["z"]))
    _move_z_rel(t_z - c_z)
    current_position["z"] = float(t_z)
    _print_dynamic_pos()
    
    _apply_rotation_gripper(d["rotation"], GRIPPER_OPEN_ANGLE)
    time.sleep(GRIPPER_SETTLE_SEC)
    
    # Absolute Int Lock for Z up
    t_z_up = int(round(z_up))
    c_z2 = int(round(current_position["z"]))
    _move_z_rel(t_z_up - c_z2)
    current_position["z"] = float(t_z_up)
    _print_dynamic_pos()
    time.sleep(0.1)

    if is_probe or d.get("is_probe"):
        _move_xy_rel(-PROBE_OFFSET_X, -PROBE_OFFSET_Y)
        current_position["x"] -= PROBE_OFFSET_X
        current_position["y"] -= PROBE_OFFSET_Y
        _print_dynamic_pos()

def run_calibration_cycle(pick_slot: str, place_slot: str, offset_x: float, offset_y: float) -> Dict[str, str]:
    global PROBE_OFFSET_X, PROBE_OFFSET_Y
    PROBE_OFFSET_X = float(offset_x)
    PROBE_OFFSET_Y = float(offset_y)
    
    src_pose = _slot_pose(pick_slot)
    dst_pose = _slot_pose(place_slot)
    
    if not src_pose or not dst_pose:
        return {"status": "error", "message": "Invalid slots provided."}
        
    try:
        # 1. Pick
        perform_pick(src_pose, is_probe=True)
        # 2. Place
        perform_place(dst_pose, is_probe=True)
        # 3. Return to storage
        # (Assuming RED_PROBE_LOCATION or similar. If we just leave it at place_slot, user can retrieve manually, but let's return it to pick_slot for ease of repeated testing).
        # We'll just return it to pick_slot so the cycle is fully resettable!
        perform_pick(dst_pose, is_probe=True)
        perform_place(src_pose, is_probe=True)
        
        return {"status": "ok", "message": f"Cycle complete. Returned to {pick_slot}."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ---------------- Probing: Graph-based dummy probe tool ----------------

def measure_specific_net(
    probe_color: str,
    net_name: str,
    component_map: Dict[str, str],
    parsed_netlist: Dict,
    occupied_slots: List[str],
) -> Dict[str, str]:
    """
    Places a dummy probe using Smart Geometric Topology.
    Includes GR rail fallback and Horizontal Breadboard Rail scanning.
    """
    global RED_PROBE_LOCATION, BLACK_PROBE_LOCATION
    _refresh_positions_and_inventory()

    probe_color = (probe_color or "").upper()
    if probe_color not in ("RED", "BLACK"):
        return {"status": "error", "message": "Invalid probe. Use RED or BLACK."}

    nets = (parsed_netlist or {}).get("nets", {})
    net_name_str = str(net_name or "").strip()
    occupied_set = set(occupied_slots or [])

    # 1. Check if it's the Ground Net
    ground_net_name = _find_ground_net_name(parsed_netlist)
    is_ground = (net_name_str.upper() in ("GND", "0", "GROUND")) or (ground_net_name and net_name_str == ground_net_name)

    target_slot = None

    if is_ground:
        target_slot = None
        anchor = _pick_anchor_for_ground_net(ground_net_name or net_name_str, parsed_netlist, component_map)
        
        if anchor:
            _, anchor_col, anchor_row = anchor
            candidate = f"{anchor_col}{int(anchor_row) + 1}"
            
            if candidate:
                cand_match = re.match(r"([A-J])(\d+)", candidate)
                if cand_match:
                    c_char, c_row = cand_match.groups()
                    rail_cols = ['A','B','C','D','E'] if c_char in ['A','B','C','D','E'] else ['F','G','H','I','J']
                    search_cols = [c_char] + [c for c in rail_cols if c != c_char]
                    
                    for rc in search_cols:
                        rail_cand = f"{rc}{c_row}"
                        if rail_cand not in occupied_set and positions.get(rail_cand):
                            target_slot = rail_cand
                            break
                            
        if not target_slot:
            return {"status": "error", "message": "Could not determine a valid mapped slot for Ground probe near the anchor."}

    else:
        # 2. Normal Net: SMART GEOMETRY (Ignores Pin Numbers)
        conns = nets.get(net_name_str) or []
        
        net_rows = []
        for conn in conns:
            r_ref = (conn or {}).get("ref")
            slot = (component_map or {}).get(r_ref)
            if slot:
                match = re.match(r"([A-J])(\d+)", slot)
                if match:
                    net_rows.append(int(match.group(2)))
                    
        if not net_rows:
            return {"status": "error", "message": f"No mapped components found for net '{net_name_str}'"}
            
        min_net_row = min(net_rows)

        for conn in conns:
            ref = (conn or {}).get("ref")
            comp_slot = (component_map or {}).get(ref)
            
            if not comp_slot: continue

            match = re.match(r"([A-J])(\d+)", comp_slot)
            if not match: continue
            
            col_char, row_str = match.groups()
            row = int(row_str)
            col_idx = ord(col_char.upper()) - ord('A')
            candidate = None

            if row > min_net_row:
                new_col_idx = max(0, col_idx - 1)
                new_col_char = chr(ord('A') + new_col_idx)
                new_row = max(1, row - 1)
                candidate = f"{new_col_char}{new_row}"
            else:
                candidate = f"{col_char}{row + 1}"

            if candidate:
                cand_match = re.match(r"([A-J])(\d+)", candidate)
                if cand_match:
                    c_char, c_row = cand_match.groups()
                    rail_cols = ['A','B','C','D','E'] if c_char in ['A','B','C','D','E'] else ['F','G','H','I','J']
                    search_cols = [c_char] + [c for c in rail_cols if c != c_char]
                    
                    for rc in search_cols:
                        rail_cand = f"{rc}{c_row}"
                        if rail_cand not in occupied_set and positions.get(rail_cand):
                            target_slot = rail_cand
                            break
                            
            if target_slot:
                break 
    if not target_slot:
        return {
            "status": "error",
            "message": f"Could not find an empty, mapped hole for net '{net_name_str}'."
        }

    src_key = RED_PROBE_LOCATION if probe_color == "RED" else BLACK_PROBE_LOCATION
    src_pose = _slot_pose(src_key)
    dst_pose = _slot_pose(target_slot)

    if not src_pose or not dst_pose:
        return {"status": "error", "message": f"Mapping not found. Src: {bool(src_pose)}, Dst: {bool(dst_pose)}"}

    # Universal Probe Z Lock (always 80.0 mm for probing operations)
    src_pose = dict(src_pose)
    dst_pose = dict(dst_pose)
    src_pose["z"] = PROBE_Z_HEIGHT
    dst_pose["z"] = PROBE_Z_HEIGHT

    # Offset logic removed as requested by user

    try:
        say(f"Picking {probe_color} probe.")
        print(f"[{probe_color} PROBE] Picking from {src_key}")
        perform_pick(src_pose, is_probe=True)
        
        say(f"Probing {net_name_str} at {target_slot}")
        print(f"[{probe_color} PROBE] Placing at {target_slot}")
        perform_place(dst_pose, is_probe=True)

        PLACEMENT_HISTORY.append({"src": src_key, "dst": target_slot, "type": "DUMMY_PROBE", "net": net_name_str})

        if probe_color == "RED":
            RED_PROBE_LOCATION = target_slot
        else:
            BLACK_PROBE_LOCATION = target_slot

        return {"status": "ok", "probe": probe_color, "net": net_name_str, "target_slot": target_slot}
    except Exception as e:
        return {"status": "error", "message": f"Probe placement failed: {e}"}

# ---------------- Announce ----------------
def announce_text(text: str) -> None:
    try:
        say(str(text))
    except Exception:
        pass

def _find_ground_net_name(parsed_netlist: Dict) -> Optional[str]:
    if not isinstance(parsed_netlist, dict): return None
    nets = parsed_netlist.get("nets") or {}
    if not isinstance(nets, dict): return None

    for key in nets.keys():
        if str(key).upper() in ["GND", "GROUND", "0", "EARTH", "GR"] or "/GND" in str(key).upper():
            return key

    for net_name, nodes in nets.items():
        for n in (nodes or []):
            ref = str((n or {}).get("ref", "")).upper()
            pin = str((n or {}).get("pin", ""))
            
            if ref.startswith("GND"):
                return net_name
            
            if (ref.startswith("BT") or ref.startswith("V")) and pin in ["2", "-"]:
                return net_name

    return None

def _pick_anchor_for_ground_net(ground_net_name: str, parsed_netlist: Dict, component_map: Dict[str, str]) -> Optional[Tuple[str, str, int]]:
    nets = (parsed_netlist or {}).get("nets") or {}
    conns = nets.get(ground_net_name) or []
    best_ref = None
    best_row = -1
    best_col = ""

    for conn in conns:
        ref = (conn or {}).get("ref")
        if not ref: continue
        
        ref_upper = str(ref).upper()
        if "GND" in ref_upper or "BT" in ref_upper or "V" in ref_upper:
            continue

        slot = (component_map or {}).get(ref)
        if not slot: continue

        col = "".join([c for c in str(slot) if c.isalpha()]).upper()
        row = _parse_slot_row(slot)
        if row is None: continue

        if row > best_row:
            best_row = row
            best_col = col
            best_ref = ref
        elif row == best_row and col > best_col:
            best_col = col
            best_ref = ref

    if not best_ref or best_row < 0:
        return None
    return best_ref, best_col, best_row

def announce_components(data: Dict, component_map: Dict) -> None:
    _refresh_positions_and_inventory()

    voltage_map = _load_voltage_map()

    global PLACEMENT_HISTORY, placed_components
    PLACEMENT_HISTORY = []
    placed_components = []

    counts = data.get("counts", {})
    try:
        if not counts:
            say("Starting build. No components found in netlist.")
        else:
            parts = ["Starting build. The required components are"]
            for code, count in counts.items():
                name = COMPONENT_NAMES.get(str(code).upper(), f"components of type {code}")
                parts.append(f"{count} {name}")
            say(", ".join(parts) + ".")
    except Exception:
        pass

    components = data.get("components", []) or []

    for comp in components:
        ref = (comp or {}).get("ref")
        value = (comp or {}).get("value", "")
        if not ref:
            print("⚠️ Component entry missing 'ref'; skipping.")
            continue

        prefix = _ref_prefix(ref)

        if prefix in ("VK", "V", "BT"):
            try:
                say("Adjusting variable voltage knob.")
                target_v = _parse_voltage_value(value)
                if target_v is None:
                    print(f"⚠️ VK {ref} has invalid value '{value}'; skipping knob turn.")
                    continue

                target_angle = interpolate_voltage_angle(float(target_v), voltage_map)

                if pca:
                    pca.set_servo_angle(15, float(target_angle))
                    time.sleep(0.5)

                PLACEMENT_HISTORY.append({
                    "src": "VK_SERVO",
                    "dst": "VK_SERVO",
                    "inv_slot": None,
                    "inv_delta": None,
                    "ref": ref,
                    "type": "KNOB_TURN",
                    "target_v": float(target_v),
                    "target_angle": float(target_angle),
                    "value": value
                })
            except Exception as e:
                print(f"⚠️ VK knob turn failed: {e}")
            continue

        dest_slot = component_map.get(ref)
        if not dest_slot:
            warn = f"Warning: No destination slot computed for {ref}. Skipping."
            print("⚠️ " + warn)
            try:
                say(warn)
            except Exception:
                pass
            continue

        dest_pose = positions.get(dest_slot)
        if not dest_pose:
            warn = f"Warning: Destination slot {dest_slot} missing in mapping.json for {ref}. Skipping."
            print("⚠️ " + warn)
            try:
                say(warn)
            except Exception:
                pass
            continue

        comp_type = prefix[:1]

        if prefix.startswith("BT") or prefix.startswith("V") or prefix.startswith("GND"):
            source_pose = positions.get(ref)
            if not source_pose:
                warn = f"Source '{ref}' not found in positions for {ref}. Skipping."
                print("⚠️ " + warn)
                try:
                    say(warn)
                except Exception:
                    pass
                continue

            try:
                say(f"Picking {ref} from {ref}")
                perform_pick(source_pose)
                say(f"Placing {ref} at grid slot {dest_slot}")
                perform_place(dest_pose)

                PLACEMENT_HISTORY.append({
                    "src": ref,
                    "dst": dest_slot,
                    "inv_slot": None,
                    "inv_delta": None,
                    "ref": ref,
                    "type": prefix
                })
                placed_components.append(ref)
            except MovementError as e:
                err = f"Motion error while handling {ref}: {e}. Aborting build."
                print("❌ " + err)
                try:
                    say(err)
                except Exception:
                    pass
                try:
                    _safe_return_home()
                except Exception:
                    pass
                break
            except Exception as e:
                err = f"Unexpected error with {ref}: {e}. Aborting build."
                print("❌ " + err)
                try:
                    say(err)
                except Exception:
                    pass
                try:
                    _safe_return_home()
                except Exception:
                    pass
                break

            continue

        inv_slot = _find_inventory_pick_slot(comp_type, str(value))
        if not inv_slot:
            warn = f"No inventory match for {ref} type={comp_type} value='{value}'. Skipping."
            print("⚠️ " + warn)
            try:
                say(warn)
            except Exception:
                pass
            continue

        source_pose = positions.get(inv_slot)
        if not source_pose:
            warn = f"Inventory slot '{inv_slot}' has no calibrated position in mapping.json. Skipping {ref}."
            print("⚠️ " + warn)
            try:
                say(warn)
            except Exception:
                pass
            continue

        try:
            inventory[inv_slot]["count"] = int(inventory[inv_slot].get("count", 0)) - 1
        except Exception:
            inventory[inv_slot]["count"] = 0

        try:
            say(f"Picking {ref} ({value}) from {inv_slot}")
            perform_pick(source_pose)
            say(f"Placing {ref} at grid slot {dest_slot}")
            perform_place(dest_pose)

            PLACEMENT_HISTORY.append({
                "src": inv_slot,
                "dst": dest_slot,
                "inv_slot": inv_slot,
                "inv_delta": -1,
                "ref": ref,
                "type": comp_type
            })
            placed_components.append(ref)
        except MovementError as e:
            err = f"Motion error while handling {ref}: {e}. Aborting build."
            print("❌ " + err)
            try:
                say(err)
            except Exception:
                pass
            try:
                _safe_return_home()
            except Exception:
                pass
            break
        except Exception as e:
            err = f"Unexpected error with {ref}: {e}. Aborting build."
            print("❌ " + err)
            try:
                say(err)
            except Exception:
                pass
            try:
                _safe_return_home()
            except Exception:
                pass
            break

    # ---------------- Dynamic Ground Jumper ----------------
    try:
        parsed_netlist = data if isinstance(data, dict) else {}
        ground_net_name = _find_ground_net_name(parsed_netlist)

        if not ground_net_name:
            print("⚠️ Could not determine ground net name; skipping dynamic ground jumper placement.")
        else:
            anchor = _pick_anchor_for_ground_net(ground_net_name, parsed_netlist, component_map)
            if not anchor:
                print(f"⚠️ No anchor component found for ground net '{ground_net_name}'; skipping ground jumper placement.")
            else:
                anchor_ref, anchor_col, anchor_row = anchor

                ground_row = int(anchor_row) + 2
                target_slot_1 = f"GR{ground_row}"
                target_slot_2 = f"{anchor_col}{ground_row}"

                say("Placing dynamic ground connection.")

                pose_park_1 = positions.get("GR1")    
                pose_park_2 = positions.get("GR3")    
                pose_target_1 = positions.get(target_slot_1)
                pose_target_2 = positions.get(target_slot_2)

                if pose_park_1 and pose_target_1:
                    say("Picking ground jumper end one from GR1.")    
                    perform_pick(pose_park_1)
                    say(f"Placing ground jumper end one at {target_slot_1}")
                    perform_place(pose_target_1)
                    PLACEMENT_HISTORY.append({
                        "src": "GR1",    
                        "dst": target_slot_1,
                        "inv_slot": None,
                        "inv_delta": None,
                        "ref": "GND_JUMPER_END_1",
                        "type": "WIRE",
                        "net": ground_net_name,
                    })

                if pose_park_2 and pose_target_2:
                    say("Picking ground jumper end two from GR3.")    
                    perform_pick(pose_park_2)
                    say(f"Placing ground jumper end two at {target_slot_2}")
                    perform_place(pose_target_2)
                    PLACEMENT_HISTORY.append({
                        "src": "GR3",    
                        "dst": target_slot_2,
                        "inv_slot": None,
                        "inv_delta": None,
                        "ref": "GND_JUMPER_END_2",
                        "type": "WIRE",
                        "net": ground_net_name,
                    })

    except Exception as e:
        print(f"⚠️ Dynamic ground connection failed: {e}")

    try:
        _safe_return_home()
        say("Build complete.")
    except Exception:
        pass


# ---------------- Homing (ABSOLUTE MATH LOCK) ----------------
def _safe_return_home():
    t_z_up = int(round(z_up))
    c_z = int(round(current_position["z"]))
    _move_z_rel(t_z_up - c_z)
    current_position["z"] = float(t_z_up)

    t_x = int(round(home_pos["x"]))
    t_y = int(round(home_pos["y"]))
    c_x = int(round(current_position["x"]))
    c_y = int(round(current_position["y"]))
    _move_xy_rel(t_x - c_x, t_y - c_y)
    current_position["x"] = float(t_x)
    current_position["y"] = float(t_y)
    
    _apply_rotation_gripper(ROT_HORIZONTAL_ANGLE, GRIPPER_CLOSED_ANGLE)


def return_home() -> Dict[str, str]:
    try:
        _safe_return_home()
        return {"status": "ok", "message": "Returned to home"}
    except Exception as e:
        return {"status": "error", "message": f"Return home failed: {e}"}


# ---------------- Public Web Remote Control API ----------------
def manual_jog(dx: int, dy: int, dz: int) -> Dict[str, float]:
    try:
        _move_xy_rel(int(dx), int(dy))
        current_position["x"] += int(dx)
        current_position["y"] += int(dy)
        _move_z_rel(int(dz))
        current_position["z"] += int(dz)
    except MovementError as e:
        print(f"❌ Manual jog movement error: {e}")
    except Exception as e:
        print(f"❌ Manual jog unexpected error: {e}")
    finally:
        _apply_rotation_gripper(ROT_HORIZONTAL_ANGLE, current_position["gripper"])
        return dict(current_position)


def move_to_specific_slot(slot_key: str) -> bool:
    try:
        _refresh_positions_and_inventory()
        pose = positions.get(str(slot_key))
        if not pose:
            print(f"⚠️ Position '{slot_key}' not found in mapping.json.")
            return False

        d = _coerce_pose(pose)

        t_z_up = int(round(z_up))
        c_z = int(round(current_position["z"]))
        _move_z_rel(t_z_up - c_z)
        current_position["z"] = float(t_z_up)

        t_x = int(round(d["x"]))
        t_y = int(round(d["y"]))
        c_x = int(round(current_position["x"]))
        c_y = int(round(current_position["y"]))
        _move_xy_rel(t_x - c_x, t_y - c_y)
        current_position["x"] = float(t_x)
        current_position["y"] = float(t_y)

        _apply_rotation_gripper(d["rotation"], d["gripper"])

        t_z = int(round(d["z"]))
        c_z2 = int(round(current_position["z"]))
        _move_z_rel(t_z - c_z2)
        current_position["z"] = float(t_z)

        print(f"[robot_controller] Moved to slot '{slot_key}' at ({current_position['x']},{current_position['y']},{current_position['z']}).")
        return True
    except MovementError as e:
        print(f"❌ Move to slot '{slot_key}' failed: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error moving to slot '{slot_key}': {e}")
        return False


def manual_move_xy_to_slot(slot_key: str) -> bool:
    """Moves to XY and Rotation, but keeps Z high and gripper unchanged."""
    global TARGET_Z_DEPTH
    try:
        _refresh_positions_and_inventory()
        pose = positions.get(str(slot_key))
        if not pose: return False
        d = _coerce_pose(pose)

        t_z_up = int(round(z_up))
        c_z = int(round(current_position["z"]))
        _move_z_rel(t_z_up - c_z)
        current_position["z"] = float(t_z_up)

        t_x = int(round(d["x"]))
        t_y = int(round(d["y"]))
        c_x = int(round(current_position["x"]))
        c_y = int(round(current_position["y"]))
        _move_xy_rel(t_x - c_x, t_y - c_y)
        current_position["x"] = float(t_x)
        current_position["y"] = float(t_y)

        _apply_rotation_gripper(d["rotation"], current_position["gripper"])

        TARGET_Z_DEPTH = d["z"]
        return True
    except Exception:
        return False


def execute_local_pick() -> bool:
    """Drops down, grabs, and comes back up using absolute integer math."""
    global TARGET_Z_DEPTH
    try:
        _apply_rotation_gripper(current_position["rotation"], GRIPPER_OPEN_ANGLE)
        time.sleep(GRIPPER_SETTLE_SEC)
        
        t_z = int(round(TARGET_Z_DEPTH))
        c_z = int(round(current_position["z"]))
        _move_z_rel(t_z - c_z)
        current_position["z"] = float(t_z)
        
        _apply_rotation_gripper(current_position["rotation"], GRIPPER_CLOSED_ANGLE)
        time.sleep(GRIPPER_SETTLE_SEC)
        
        t_z_up = int(round(z_up))
        c_z2 = int(round(current_position["z"]))
        _move_z_rel(t_z_up - c_z2)
        current_position["z"] = float(t_z_up)
        return True
    except Exception:
        return False


def execute_local_place() -> bool:
    """Drops down, releases, and comes back up using absolute integer math."""
    global TARGET_Z_DEPTH
    try:
        t_z = int(round(TARGET_Z_DEPTH))
        c_z = int(round(current_position["z"]))
        _move_z_rel(t_z - c_z)
        current_position["z"] = float(t_z)
        
        _apply_rotation_gripper(current_position["rotation"], GRIPPER_OPEN_ANGLE)
        time.sleep(GRIPPER_SETTLE_SEC)
        
        t_z_up = int(round(z_up))
        c_z2 = int(round(current_position["z"]))
        _move_z_rel(t_z_up - c_z2)
        current_position["z"] = float(t_z_up)
        return True
    except Exception:
        return False
        

def move_probe(probe_color: str, target_slot: str) -> Dict[str, str]:
    global RED_PROBE_LOCATION, BLACK_PROBE_LOCATION
    _refresh_positions_and_inventory()

    probe_color = (probe_color or "").upper()
    if probe_color not in ("RED", "BLACK"):
        return {"status": "error", "message": "Invalid probe_color. Use 'RED' or 'BLACK'."}

    src_key = RED_PROBE_LOCATION if probe_color == "RED" else BLACK_PROBE_LOCATION
    src_pose = _slot_pose(src_key)
    dst_pose = _slot_pose(target_slot)

    if not src_pose:
        return {"status": "error", "message": f"Source pose '{src_key}' not found."}
    if not dst_pose:
        return {"status": "error", "message": f"Target slot '{target_slot}' not found in mapping.json."}

    # Universal Probe Z Lock
    src_pose = dict(src_pose)
    dst_pose = dict(dst_pose)
    src_pose["z"] = PROBE_Z_HEIGHT
    dst_pose["z"] = PROBE_Z_HEIGHT

    try:
        say(f"Moving {probe_color} probe from {src_key} to {target_slot}.")
        perform_pick(src_pose, is_probe=True)
        perform_place(dst_pose, is_probe=True)

        PLACEMENT_HISTORY.append({'src': src_key, 'dst': target_slot})

        if probe_color == "RED":
            RED_PROBE_LOCATION = target_slot
        else:
            BLACK_PROBE_LOCATION = target_slot

        return {"status": "ok", "probe": probe_color, "from": src_key, "to": target_slot}
    except MovementError as e:
        msg = f"Movement error moving {probe_color} probe: {e}"
        print("❌ " + msg)
        try:
            say(msg)
        except Exception:
            pass
        return {"status": "error", "message": msg}
    except Exception as e:
        msg = f"Unexpected error moving {probe_color} probe: {e}"
        print("❌ " + msg)
        try:
            say(msg)
        except Exception:
            pass
        return {"status": "error", "message": msg}


def return_probes() -> Dict[str, str]:
    global RED_PROBE_LOCATION, BLACK_PROBE_LOCATION
    _refresh_positions_and_inventory()
    red_storage = PROBE_RED_STORAGE
    black_storage = PROBE_BLACK_STORAGE

    results = {}
    try:
        red_src_pose = _slot_pose(RED_PROBE_LOCATION)
        red_dst_pose = _slot_pose(red_storage)
        if red_src_pose and red_dst_pose and RED_PROBE_LOCATION != red_storage:
            red_src_pose = dict(red_src_pose)
            red_dst_pose = dict(red_dst_pose)
            red_src_pose["z"] = PROBE_Z_HEIGHT
            red_dst_pose["z"] = PROBE_Z_HEIGHT
            say("Returning RED probe to storage.")
            perform_pick(red_src_pose, is_probe=True)
            perform_place(red_dst_pose, is_probe=True)
        results["red"] = "ok"
    except Exception as e:
        results["red"] = f"error: {e}"

    try:
        black_src_pose = _slot_pose(BLACK_PROBE_LOCATION)
        black_dst_pose = _slot_pose(black_storage)
        if black_src_pose and black_dst_pose and BLACK_PROBE_LOCATION != black_storage:
            black_src_pose = dict(black_src_pose)
            black_dst_pose = dict(black_dst_pose)
            black_src_pose["z"] = PROBE_Z_HEIGHT
            black_dst_pose["z"] = PROBE_Z_HEIGHT
            say("Returning BLACK probe to storage.")
            perform_pick(black_src_pose, is_probe=True)
            perform_place(black_dst_pose, is_probe=True)
        results["black"] = "ok"
    except Exception as e:
        results["black"] = f"error: {e}"

    RED_PROBE_LOCATION = red_storage
    BLACK_PROBE_LOCATION = black_storage

    return {"status": "ok", "details": results}


def clear_board() -> Dict[str, object]:
    _refresh_positions_and_inventory()
    global PLACEMENT_HISTORY

    if not PLACEMENT_HISTORY:
        msg = "Board is already clear."
        print("ℹ️ " + msg)
        try:
            say(msg)
        except Exception:
            pass
        return {"status": "ok", "message": msg, "undone_count": 0, "failed_count": 0}

    undone = 0
    failed = 0
    restored = 0

    for item in reversed(PLACEMENT_HISTORY):
        src_key = item.get('src')
        dst_key = item.get('dst')
        if not src_key or not dst_key:
            print(f"⚠️ Invalid history item skipped: {item}")
            failed += 1
            continue

        src_pose = positions.get(src_key)
        dst_pose = positions.get(dst_key)
        if not src_pose or not dst_pose:
            print(f"⚠️ Missing pose for undo (src={src_key}, dst={dst_key}); skipping.")
            failed += 1
            continue

        src_pose = dict(src_pose)
        dst_pose = dict(dst_pose)
        if item.get("type") == "DUMMY_PROBE":
            src_pose["z"] = PROBE_Z_HEIGHT
            dst_pose["z"] = PROBE_Z_HEIGHT

        is_probe = (item.get("type") == "DUMMY_PROBE")
        try:
            perform_pick(dst_pose, is_probe=is_probe)
            perform_place(src_pose, is_probe=is_probe)
            undone += 1

            inv_slot = item.get("inv_slot")
            inv_delta = item.get("inv_delta")
            if inv_slot and isinstance(inventory.get(inv_slot), dict) and inv_delta is not None:
                try:
                    inventory[inv_slot]["count"] = int(inventory[inv_slot].get("count", 0)) - int(inv_delta)
                    restored += 1
                except Exception:
                    pass
        except MovementError as e:
            print(f"❌ Undo move failed (src={src_key}, dst={dst_key}): {e}")
            failed += 1
        except Exception as e:
            print(f"❌ Unexpected error during undo (src={src_key}, dst={dst_key}): {e}")
            failed += 1

    try:
        _safe_return_home()
    except Exception as e:
        print(f"⚠️ Return home after clear_board failed: {e}")

    PLACEMENT_HISTORY = []
    msg = f"Board cleared. Inventory restored for {restored} item(s)."
    print("✅ " + msg)
    try:
        say(msg)
    except Exception:
        pass
    return {"status": "ok", "message": msg, "undone_count": undone, "failed_count": failed, "inventory_restored": restored}


def reset_memory() -> Dict[str, str]:
    global placed_components
    placed_components = []
    print("[robot_controller] Memory reset: placed_components cleared.")
    return {"status": "ok", "message": "placed_components cleared"}


def _initialize_globals_at_import():
    global ser, pca, positions, inventory, z_up, home_pos, current_position
    _refresh_positions_and_inventory()
    z_up = 0.0
    home_pos = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": ROT_HORIZONTAL_ANGLE, "gripper": GRIPPER_CLOSED_ANGLE}
    args = _mk_args()

    pca_candidate = init_servos(args, None)
    if pca_candidate is None:
        print("[WARNING] PCA9685 servos not detected (running in offline/desktop mode).")
    globals()["pca"] = pca_candidate

    ser_candidate = open_serial(None, args)
    if ser_candidate is None:
        print("[WARNING] Serial to STM32 controller not detected (running in offline/desktop mode).")
    globals()["ser"] = ser_candidate

    current_position = {
        "x": home_pos["x"],
        "y": home_pos["y"],
        "z": z_up,
        "rotation": ROT_HORIZONTAL_ANGLE,
        "gripper": GRIPPER_CLOSED_ANGLE,
    }
    _apply_rotation_gripper(current_position["rotation"], current_position["gripper"])


_initialize_globals_at_import()
