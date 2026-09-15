from flask import Blueprint, request, jsonify, render_template_string
import os
import subprocess
import threading
import json
from datetime import datetime
from werkzeug.utils import secure_filename

# Import your custom modules
import robot_controller
import netlist_parser
import circuit_analyzer
import layout_planner  # use the planner
import cognitive_synthesizer  # synthesis engine
from templates import HTML_PAGE  # Import the HTML string

# Create a Blueprint
bp = Blueprint('main', __name__)

UPLOAD_FOLDER = 'uploads'

# --- Globals for latest parsed/planned state ---
LAST_PARSED = None
LAST_COMPONENT_MAP = None

def _export_netlist(sch_path, net_path):
    cmd = [
        'kicad-cli', 'sch', 'export', 'netlist',
        '--format', 'kicadsexpr', '--output', net_path, sch_path
    ]
    subprocess.run(cmd, check=True)

def _load_inventory_from_mapping() -> dict:
    candidates = [
        os.path.join(os.path.dirname(os.path.realpath(__file__)), "mapping.json"),
        os.path.join(os.path.expanduser("~"), "CognitiveLabot", "mapping.json"),
    ]
    for path in candidates:
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("inventory"), dict):
                    return data["inventory"]
        except Exception:
            continue
    return {}

def _load_positions_from_mapping() -> dict:
    candidates = [
        os.path.join(os.path.dirname(os.path.realpath(__file__)), "mapping.json"),
        os.path.join(os.path.expanduser("~"), "CognitiveLabot", "mapping.json"),
    ]
    for path in candidates:
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("positions"), dict):
                    return data["positions"]
        except Exception:
            continue
    return {}

# -------------------------------------------------------------------
# Ground Slot Auto-Detector (Robust Version)
# -------------------------------------------------------------------
def get_ground_slots(parsed, comp_map):
    gr_slots = []
    if not comp_map or not parsed: 
        return gr_slots

    # Helper to safely get data whether 'parsed' is an Object or a Dict
    def get_val(obj, key):
        if isinstance(obj, dict):
            return obj.get(key)
        return getattr(obj, key, None)

    nets_data = get_val(parsed, 'nets') or {}
    comps_data = get_val(parsed, 'components') or []

    # --- STEP 1: Find the Net ID connected to Ground ---
    ground_net_name = None
    
    # Strategy A: Check for explicit Net Names (e.g. "GND", "/GND")
    for net_name in nets_data.keys():
        upper = str(net_name).upper()
        if upper in ["GND", "GROUND", "0", "EARTH", "GR", "COMMON"] or "/GND" in upper:
            ground_net_name = net_name
            break
    
    # Strategy B: If A failed, check for a "GND" Symbol (Common in Drawing)
    if not ground_net_name:
        for comp in comps_data:
            c_type = comp.get('type') if isinstance(comp, dict) else getattr(comp, 'type', '')
            c_ref = comp.get('ref') if isinstance(comp, dict) else getattr(comp, 'ref', '')
            
            if str(c_type).upper() == 'GND' or 'GND' in str(c_ref).upper():
                # Find net connected to this GND component
                for net_name, connections in nets_data.items():
                    for conn in connections:
                        # Safety check for connection format
                        conn_ref = conn.get('ref') if isinstance(conn, dict) else getattr(conn, 'ref', '')
                        if conn_ref == c_ref:
                            ground_net_name = net_name
                            break
                    if ground_net_name: break
            if ground_net_name: break

    # Strategy C: Check Battery Negative (BT* Pin 2 or -) (Common in Uploads)
    if not ground_net_name:
        for comp in comps_data:
            c_ref = comp.get('ref') if isinstance(comp, dict) else getattr(comp, 'ref', '')
            # Look for Battery (BT1, BT2...) AND Variable Voltage (V*)
            if str(c_ref).upper().startswith("BT") or str(c_ref).upper().startswith("V"):
                # Find net connected to Pin 2 (-)
                for net_name, connections in nets_data.items():
                    for conn in connections:
                        conn_ref = conn.get('ref') if isinstance(conn, dict) else getattr(conn, 'ref', '')
                        conn_pin = str(conn.get('pin') if isinstance(conn, dict) else getattr(conn, 'pin', ''))
                        
                        if conn_ref == c_ref and conn_pin in ["2", "-"]:
                            ground_net_name = net_name
                            print(f"⚡ Ground Logic: Inferred Ground from {c_ref} Negative Pin.")
                            break
                    if ground_net_name: break
            if ground_net_name: break

    if not ground_net_name:
        print("⚡ Ground Logic: No Ground Net detected (Tried Names, GND Symbols, and Batteries).")
        return gr_slots

    # --- STEP 2: Find all OTHER components connected to that Ground Net ---
    connected_refs = []
    raw_connections = nets_data[ground_net_name]
    for conn in raw_connections:
        c_ref = conn.get('ref') if isinstance(conn, dict) else getattr(conn, 'ref', '')
        if c_ref:
            connected_refs.append(c_ref)

    # --- STEP 3: Find the lowest physical slot among them ---
    target_row = -1
    target_col = "A"
    found_ground_anchor = False

    for ref in connected_refs:
        # Skip the sources themselves (GND symbols, Batteries)
        if "GND" in str(ref).upper() or "BT" in str(ref).upper() or "V" in str(ref).upper(): 
            continue

        # Check this component's position in the map
        if ref in comp_map:
            slot = comp_map[ref]
            try:
                col = "".join([c for c in str(slot) if c.isalpha()]).upper()
                digits = "".join([c for c in str(slot) if c.isdigit()])
                if digits:
                    r = int(digits)
                    # We want the lowest component (highest row number)
                    if r > target_row:
                        target_row = r
                        target_col = col
                        found_ground_anchor = True
            except:
                continue

    if not found_ground_anchor:
        # Previously this returned an empty list and the build proceeded without a
        # ground connection -- a silent degradation producing an incomplete circuit.
        # Fail loudly instead, so the spatial validation stage aborts.
        raise layout_planner.PlanningError(
            f"Ground net '{ground_net_name}' was resolved but no placed component is "
            f"mapped to it, so no ground jumper can be anchored. The circuit would be "
            f"assembled without a ground connection."
        )

    # --- STEP 4: Calculate Dynamic Jumper (Row + 2) ---
    ground_row = target_row + 2
    
    target_slot_1 = f"GR{ground_row}"        
    target_slot_2 = f"{target_col}{ground_row}" 

    print(f"⚡ Ground Logic: Grounding '{ground_net_name}' at {target_col}{target_row} -> Jumper at {target_slot_1} & {target_slot_2}")
    
    gr_slots.extend([target_slot_1, target_slot_2])
    return gr_slots

def _ground_slots_or_empty(parsed, comp_map):
    """Ground slots for collision-avoidance use only.

    The probe-positioning routes need the ground jumper's footprint so the probes
    do not collide with it. On an already-assembled board a missing anchor is not
    a reason to refuse a measurement, so the PlanningError is downgraded here.
    The build paths call get_ground_slots() directly and must abort.
    """
    try:
        return get_ground_slots(parsed, comp_map)
    except layout_planner.PlanningError as e:
        print(f"⚠️ Ground slots unavailable for collision avoidance: {e}")
        return []


# --- ROUTES ---

@bp.route('/', methods=['GET'])
def index():
    cols = list(range(1, 29))  # 1..28
    rows = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']
    inventory = _load_inventory_from_mapping()
    return render_template_string(HTML_PAGE, cols=cols, rows=rows, inventory=inventory)

@bp.route('/go_home', methods=['POST'])
def go_home():
    result = robot_controller.return_home()
    code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), code

@bp.route('/upload', methods=['POST'])
def upload():
    global LAST_PARSED, LAST_COMPONENT_MAP
    
    # Check if this is a 'forced' apply (user confirmed synthesis)
    force = request.form.get('force') == 'true'
    
    if not force:
        file = request.files.get('file')
        if not file or file.filename == '':
            return jsonify({"status": "error", "message": "No file selected."}), 400
        if not file.filename.endswith('.kicad_sch'):
            return jsonify({"status": "error", "message": "Invalid file type."}), 400

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        original_filename = secure_filename(file.filename)
        sch_path = os.path.join(UPLOAD_FOLDER, f"{timestamp}_{original_filename}")
        file.save(sch_path)

        netlist_path = sch_path.replace('.kicad_sch', '.net')
        try:
            _export_netlist(sch_path, netlist_path)
        except Exception as e:
            return jsonify({"status": "error", "message": f"Export failed: {e}"}), 500

        parsed = netlist_parser.parse(netlist_path)
        LAST_PARSED = parsed # Temporarily store for the re-run if needed
    else:
        # Use the already parsed netlist from memory if forcing synthesis
        parsed = LAST_PARSED

    if not parsed:
        return jsonify({"status": "error", "message": "Parse failed."}), 500

    inv = _load_inventory_from_mapping()
    
    # --- COGNITIVE SYNTHESIS CHECK ---
    # analyze only if force=False; apply fixes if force=True
    synthesized, report_data = cognitive_synthesizer.synthesize_missing_components(parsed, inv, apply_fixes=True)
    
    # If synthesis found issues and we haven't forced it yet, ask for confirmation
    if report_data.get("status") == "confirmation_needed":
        return jsonify({
            "status": "confirmation_needed",
            "alerts": report_data.get("alerts", []),
            "parsed_netlist": parsed 
        })
    # ---------------------------------

    try:
        component_to_slot_map = layout_planner.generate_placement_plan(synthesized)
    except Exception as e:
        return jsonify({"status": "error", "message": f"Planner error: {e}"}), 500

    LAST_PARSED = synthesized
    LAST_COMPONENT_MAP = component_to_slot_map

    # 1. Get standard component slots
    occupied_slots = list(component_to_slot_map.values())
    
    # 2. Add the dynamic Ground Jumper slots
    try:
        ground_slots = get_ground_slots(LAST_PARSED, LAST_COMPONENT_MAP)
    except layout_planner.PlanningError as e:
        return jsonify({"status": "error", "message": f"Ground resolution error: {e}"}), 500
    occupied_slots.extend(ground_slots)

    # 3. Sort and unique
    occupied_slots = sorted(set(occupied_slots))

    # --- NEW: Short/Open Circuit & Recognition Check ---
    final_report = report_data.get("msg", "")
    extra_msgs = []
    try:
        # Check for shorts/opens
        analysis = circuit_analyzer.analyze_topology(LAST_PARSED)
        if "Circuit Error" in analysis.get('description', '') or "Short circuit" in analysis.get('description', '') or "CRITICAL DANGER" in analysis.get('description', ''):
            extra_msgs.append(analysis['description'])
            
        # Recognize circuit (Diode Bridge, etc.)
        import circuit_recognizer
        recognition = circuit_recognizer.recognize(LAST_PARSED)
        if recognition:
            extra_msgs.append(f"Recognized Circuit: {recognition['name']}")
    except Exception as e:
        print(f"Analysis error: {e}")

    if extra_msgs:
        combined = " | ".join(extra_msgs)
        final_report = f"{final_report} | {combined}" if final_report else combined
    # ---------------------------------------------------
    import circuit_recognizer

    return jsonify({
        "status": "ok",
        "occupied_slots": occupied_slots,
        "ground_slots": ground_slots,
        "synthesis_report": final_report,
        "parsed_netlist": parsed,
        "recognized_circuit": circuit_recognizer.recognize(parsed)
    })
@bp.route('/measure_single_net', methods=['POST'])
def measure_single_net():
    global LAST_PARSED, LAST_COMPONENT_MAP
    if LAST_PARSED is None or LAST_COMPONENT_MAP is None:
        return jsonify({"status": "error", "message": "No netlist loaded."}), 400

    payload = request.get_json(force=True) or {}
    probe = str(payload.get("probe", "")).strip().upper()
    net_name = str(payload.get("net_name", "")).strip()

    if not probe or not net_name:
        return jsonify({"status": "error", "message": "Provide valid probe and net_name."}), 400

    occupied_slots = list(LAST_COMPONENT_MAP.values())
    occupied_slots.extend(_ground_slots_or_empty(LAST_PARSED, LAST_COMPONENT_MAP))
    
    # Ensures the probes don't crash into each other
    if hasattr(robot_controller, "RED_PROBE_LOCATION"):
        occupied_slots.append(getattr(robot_controller, "RED_PROBE_LOCATION"))
    if hasattr(robot_controller, "BLACK_PROBE_LOCATION"):
        occupied_slots.append(getattr(robot_controller, "BLACK_PROBE_LOCATION"))

    result = robot_controller.measure_specific_net(probe, net_name, LAST_COMPONENT_MAP, LAST_PARSED, occupied_slots)
    
    return jsonify(result), 200 if result.get("status") == "ok" else 400

@bp.route('/announce_text', methods=['POST'])
def announce_text_route():
    payload = request.get_json(force=True) or {}
    msg = payload.get("text", "")
    if msg:
        try:
            robot_controller.announce_text(msg)
        except Exception:
            pass
    return jsonify({"status": "ok"})
@bp.route('/execute_measurement', methods=['POST'])
def execute_measurement():
    global LAST_PARSED, LAST_COMPONENT_MAP
    if LAST_PARSED is None or LAST_COMPONENT_MAP is None:
        return jsonify({"status": "error", "message": "No netlist loaded. Upload a schematic first."}), 400

    payload = request.get_json(force=True) or {}
    red_net = str(payload.get("red_net", "")).strip()
    black_net = str(payload.get("black_net", "")).strip()

    if not red_net or not black_net:
        return jsonify({"status": "error", "message": "Provide red_net and black_net."}), 400

    occupied_slots = list(LAST_COMPONENT_MAP.values())
    occupied_slots.extend(_ground_slots_or_empty(LAST_PARSED, LAST_COMPONENT_MAP))
    
    if hasattr(robot_controller, "RED_PROBE_LOCATION"):
        occupied_slots.append(getattr(robot_controller, "RED_PROBE_LOCATION"))
    if hasattr(robot_controller, "BLACK_PROBE_LOCATION"):
        occupied_slots.append(getattr(robot_controller, "BLACK_PROBE_LOCATION"))

    red_result = robot_controller.measure_specific_net('RED', red_net, LAST_COMPONENT_MAP, LAST_PARSED, occupied_slots)
    if red_result.get("status") != "ok":
        return jsonify(red_result), 400

    red_slot = red_result.get("target_slot")
    if red_slot:
        occupied_slots.append(red_slot)

    black_result = robot_controller.measure_specific_net('BLACK', black_net, LAST_COMPONENT_MAP, LAST_PARSED, occupied_slots)
    if black_result.get("status") != "ok":
        return jsonify(black_result), 400

    msg = f"Measuring voltage between {red_net} and {black_net}."
    print(msg)
    try:
        robot_controller.announce_text(msg)
    except Exception:
        pass

    return jsonify({"status": "ok", "message": msg, "red": red_result, "black": black_result})

@bp.route('/apply_designer_plan', methods=['POST'])
def apply_designer_plan():
    global LAST_PARSED, LAST_COMPONENT_MAP
    
    payload = request.get_json(force=True) or {}
    
    # Handle wrapped vs unwrapped payload (depends on JS implementation)
    if "netlist" in payload:
        netlist_data = payload["netlist"]
        force = payload.get("force", True)  # <-- Changed to True
    else:
        netlist_data = payload
        force = True  # <-- Changed to True

    if not isinstance(netlist_data.get("components"), list) or not isinstance(netlist_data.get("nets"), dict):
        return jsonify({"status": "error", "message": "Invalid netlist payload."}), 400

    inv = _load_inventory_from_mapping()
    
    # --- COGNITIVE SYNTHESIS CHECK ---
    synthesized, report_data = cognitive_synthesizer.synthesize_missing_components(netlist_data, inv, apply_fixes=force)
    
    if report_data.get("status") == "confirmation_needed":
        return jsonify({
            "status": "confirmation_needed",
            "alerts": report_data.get("alerts", [])
        })
    # ---------------------------------

    try:
        component_to_slot_map = layout_planner.generate_placement_plan(synthesized)
    except Exception as e:
        return jsonify({"status": "error", "message": f"Planner error: {e}"}), 500

    LAST_PARSED = synthesized
    LAST_COMPONENT_MAP = component_to_slot_map

    # 1. Get standard component slots
    occupied_slots = list(component_to_slot_map.values())
    
    # 2. Add the dynamic Ground Jumper slots
    try:
        ground_slots = get_ground_slots(LAST_PARSED, LAST_COMPONENT_MAP)
    except layout_planner.PlanningError as e:
        return jsonify({"status": "error", "message": f"Ground resolution error: {e}"}), 500
    occupied_slots.extend(ground_slots)

    # 3. Sort and unique
    occupied_slots = sorted(set(occupied_slots))
    
    # --- NEW: Short/Open Circuit & Recognition Check ---
    final_report = report_data.get("msg", "")
    extra_msgs = []
    try:
        # Check for shorts/opens
        analysis = circuit_analyzer.analyze_topology(LAST_PARSED)
        if "Circuit Error" in analysis.get('description', '') or "Short circuit" in analysis.get('description', '') or "CRITICAL DANGER" in analysis.get('description', ''):
            extra_msgs.append(analysis['description'])
            
        # Recognize circuit (Diode Bridge, etc.)
        import circuit_recognizer
        recognition = circuit_recognizer.recognize(LAST_PARSED)
        if recognition:
            extra_msgs.append(f"Recognized Circuit: {recognition['name']}")
    except Exception as e:
        print(f"Analysis error: {e}")

    if extra_msgs:
        combined = " | ".join(extra_msgs)
        final_report = f"{final_report} | {combined}" if final_report else combined
    # ---------------------------------------------------
    import circuit_recognizer
    
    return jsonify({
        "status": "ok",
        "component_map": component_to_slot_map,
        "occupied_slots": occupied_slots,
        "ground_slots": ground_slots,
        "synthesis_report": final_report,
        "recognized_circuit": circuit_recognizer.recognize(LAST_PARSED)
    })
@bp.route('/announce_topology', methods=['POST'])
def announce_topology():
    global LAST_PARSED
    if LAST_PARSED is None:
        return jsonify({"status": "error", "message": "No design loaded. Upload or draw a circuit first."}), 400

    try:
        # 1. Analyze the circuit using your updated analyzer
        analysis = circuit_analyzer.analyze_topology(LAST_PARSED)
        desc = analysis.get('description', 'No analysis available.')
        
        # 2. Announce it aloud using the robot controller (which uses your new TTS)
        robot_controller.announce_text(desc)
        
        # 3. Return the text to the frontend for the visual popup
        return jsonify({"status": "ok", "message": desc})
    except Exception as e:
        print(f"[announce_topology] Error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500
        
@bp.route('/build', methods=['POST'])
def build():
    global LAST_PARSED, LAST_COMPONENT_MAP
    if LAST_PARSED is None or LAST_COMPONENT_MAP is None:
        return jsonify({"status": "error", "message": "No design loaded. Upload or apply a plan first."}), 400

    # --- Pre-build Safety Check ---
    try:
        analysis = circuit_analyzer.analyze_topology(LAST_PARSED)
        desc = analysis.get('description', '')
        if "Circuit Error" in desc or "Short circuit" in desc or "CRITICAL DANGER" in desc:
            return jsonify({
                "status": "error", 
                "message": f"Build Aborted! {desc} Please fix the circuit first."
            }), 400
    except Exception as e:
        print(f"[build] Pre-check failed: {e}")
    # -----------------------------------

    def _run_build():
        try:
            robot_controller.announce_components(LAST_PARSED, LAST_COMPONENT_MAP)
            try:
                analysis = circuit_analyzer.analyze_topology(LAST_PARSED)
                robot_controller.announce_text(analysis.get('description', 'Build analysis complete.'))
            except Exception as e:
                print(f"[build] Analysis failed: {e}")
                robot_controller.announce_text('Build sequence initiated.')
        except Exception as e:
            print(f"[build] Background build failed: {e}")

    t = threading.Thread(target=_run_build, daemon=True)
    t.start()
    return jsonify({"status": "ok"})


@bp.route('/save_to_library', methods=['POST'])
def save_to_library():
    global LAST_PARSED
    if not LAST_PARSED:
        return jsonify({"status": "error", "message": "No circuit loaded to save."}), 400
    
    data = request.get_json(force=True)
    name = data.get("name", "Unknown Circuit")
    desc = data.get("description", "No description provided.")
    
    # Generate fingerprint based on component counts
    counts = {}
    for c in LAST_PARSED.get("components", []):
        ref = str(c.get("ref", "")).upper()
        raw_type = str(c.get("type", ref[0] if ref else "")).upper()
        
        # --- BULLETPROOF NORMALIZATION: Catch B, BT, V, VK ---
        if ref.startswith("BT") or ref.startswith("B") or ref.startswith("VK") or ref.startswith("V") or raw_type in ["BT", "B", "VK", "V"]:
            ctype = "V"
        else:
            # For standard components (R1, C1, D1) keep the first letter
            ctype = ref[0] if ref else raw_type
            
        if ctype != 'GND' and ctype != 'G':
            counts[ctype] = counts.get(ctype, 0) + 1
            
    import circuit_library
    lib = circuit_library.load_library()
    lib.append({
        "name": name,
        "description": desc,
        "fingerprint": { "component_counts": counts }
    })
    
    try:
        circuit_library.save_library(lib)
        return jsonify({"status": "ok", "message": "Circuit saved to educational library!"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@bp.route('/reset_system', methods=['POST'])
def reset_system():
    global LAST_PARSED, LAST_COMPONENT_MAP
    LAST_PARSED = None
    LAST_COMPONENT_MAP = None
    try:
        robot_controller.reset_memory()
        
        # --- FIX: Clear probe memory so ghost slots don't block the next circuit ---
        robot_controller.RED_PROBE_LOCATION = robot_controller.PROBE_RED_STORAGE
        robot_controller.BLACK_PROBE_LOCATION = robot_controller.PROBE_BLACK_STORAGE
        
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Reset failed: {e}"}), 500


@bp.route('/jog', methods=['POST'])
def jog():
    try:
        payload = request.get_json(force=True) or {}
        dx = int(payload.get('x', 0))
        dy = int(payload.get('y', 0))
        dz = int(payload.get('z', 0)) 
    except Exception:
        return jsonify({"status": "error", "message": "Invalid payload"}), 400

    pos = robot_controller.manual_jog(dx, dy, dz)
    return jsonify({"status": "ok", "position": pos})

@bp.route('/manual_move_xy', methods=['POST'])
def manual_move_xy():
    try:
        payload = request.get_json(force=True) or {}
        slot = str(payload.get('slot', '')).strip()
    except Exception:
        return jsonify({"status": "error", "message": "Invalid payload"}), 400

    if not slot:
        return jsonify({"status": "error", "message": "Missing 'slot'"}), 400

    if robot_controller.manual_move_xy_to_slot(slot):
        return jsonify({"status": "ok", "slot": slot})
    else:
        return jsonify({"status": "error", "message": f"Position {slot} is not saved."}), 400

@bp.route('/manual_pick', methods=['POST'])
def manual_pick():
    if robot_controller.execute_local_pick():
        return jsonify({"status": "ok"})
    return jsonify({"status": "error", "message": "Pick hardware sequence failed."}), 500

@bp.route('/manual_place', methods=['POST'])
def manual_place():
    if robot_controller.execute_local_place():
        return jsonify({"status": "ok"})
    return jsonify({"status": "error", "message": "Place hardware sequence failed."}), 500

@bp.route('/manual_pick_probe', methods=['POST'])
def manual_pick_probe():
    try:
        pose = {
            "x": robot_controller.current_position["x"],
            "y": robot_controller.current_position["y"],
            "z": robot_controller.current_position["z"],
            "rotation": robot_controller.current_position["rotation"]
        }
        robot_controller.perform_pick(pose, is_probe=True)
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@bp.route('/manual_place_probe', methods=['POST'])
def manual_place_probe():
    try:
        pose = {
            "x": robot_controller.current_position["x"],
            "y": robot_controller.current_position["y"],
            "z": robot_controller.current_position["z"],
            "rotation": robot_controller.current_position["rotation"]
        }
        robot_controller.perform_place(pose, is_probe=True)
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@bp.route('/probe_move', methods=['POST'])
def probe_move():
    try:
        payload = request.get_json(force=True) or {}
        probe = str(payload.get('probe', '')).strip().upper()
        slot = str(payload.get('slot', '')).strip()
    except Exception:
        return jsonify({"status": "error", "message": "Invalid payload"}), 400

    if probe not in ("RED", "BLACK") or not slot:
        return jsonify({"status": "error", "message": "Provide 'probe' (RED/BLACK) and 'slot'."}), 400

    result = robot_controller.move_probe(probe, slot)
    code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), code

@bp.route('/probes_return', methods=['POST'])
def probes_return():
    result = robot_controller.return_probes()
    code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), code

@bp.route('/clear_board', methods=['POST'])
def clear_board_route():
    result = robot_controller.clear_board()
    code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), code

@bp.route('/run_probe_calibration', methods=['POST'])
def run_probe_calibration():
    try:
        payload = request.get_json(force=True) or {}
        pick_slot = str(payload.get('pick_slot', '')).strip()
        place_slot = str(payload.get('place_slot', '')).strip()
        offset_x = float(payload.get('offset_x', 12.0))
        offset_y = float(payload.get('offset_y', 0.0))
        
        if not pick_slot or not place_slot:
            return jsonify({"status": "error", "message": "Missing pick or place slot."}), 400
            
        result = robot_controller.run_calibration_cycle(pick_slot, place_slot, offset_x, offset_y)
        code = 200 if result.get("status") == "ok" else 400
        return jsonify(result), code
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@bp.route('/api/robot/position', methods=['GET'])
def robot_position():
    try:
        current = robot_controller.current_position
        cx, cy = current.get('x', 0), current.get('y', 0)

        # Physical coordinate bounds for the breadboard grid (A1..GR28)
        BOARD_X_MIN, BOARD_X_MAX = 26.0, 566.0   # column 1 → column 28
        BOARD_Y_MIN, BOARD_Y_MAX = -6.0, 194.0    # GR row  → A row

        # Physical coordinate bounds for the component tray (TA1..TF4)
        TRAY_X_MIN, TRAY_X_MAX = 6.0, 206.0       # col A → col F
        TRAY_Y_MIN, TRAY_Y_MAX = 244.0, 424.0     # row 1 → row 4

        # Decide which region the robot head is closest to
        if cy < 220:
            region = "board"
            dx = BOARD_X_MAX - BOARD_X_MIN or 1
            dy = BOARD_Y_MAX - BOARD_Y_MIN or 1
            frac_x = max(0.0, min(1.0, (cx - BOARD_X_MIN) / dx))
            frac_y = max(0.0, min(1.0, (BOARD_Y_MAX - cy) / dy))  # Y inverted
        else:
            region = "tray"
            dx = TRAY_X_MAX - TRAY_X_MIN or 1
            dy = TRAY_Y_MAX - TRAY_Y_MIN or 1
            frac_x = max(0.0, min(1.0, (cx - TRAY_X_MIN) / dx))
            frac_y = max(0.0, min(1.0, (cy - TRAY_Y_MIN) / dy))

        return jsonify({
            "status": "ok",
            "x": cx,
            "y": cy,
            "z": current.get('z', 0),
            "region": region,
            "frac_x": round(frac_x, 4),
            "frac_y": round(frac_y, 4)
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
