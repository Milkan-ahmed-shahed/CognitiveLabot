"""Fault-injection test of the safety gate (IEEE Access review, comment 2).

Every fault goes through the real Flask route functions (/apply_designer_plan
then /build) and the real robot_controller. Only the hardware boundary is
replaced: cnc_control.send_command (the serial link to the STM32) and the
servo driver are stubs that RECORD every command. For each fault the test
asserts that zero MOVE commands reached the serial port.

A valid circuit is run last as a positive control: it must produce MOVE
commands and finish with "Build complete".

Runs without hardware, Flask or pyserial.  Usage:  python test_gate_fault_injection.py
"""
import copy
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.join(HERE, "..", "host")
sys.path.insert(0, HOST)

# ------------------------------------------------------------- hardware stubs
SERIAL_LOG = []
SPOKEN = []


def _send_command(ser, cmd):
    SERIAL_LOG.append(cmd.strip())
    return ["ACK"]


cnc = types.ModuleType("cnc_control")
cnc.open_serial = lambda *a, **k: object()
cnc.init_servos = lambda *a, **k: None
cnc.load_positions = lambda *a, **k: {}
cnc.send_command = _send_command
cnc.wait_until_idle = lambda *a, **k: None
cnc.apply_servo_angles = lambda *a, **k: None
sys.modules["cnc_control"] = cnc

tts = types.ModuleType("tts_controller")
tts.say = lambda text: SPOKEN.append(str(text))
sys.modules["tts_controller"] = tts

# ------------------------------------------------------------- minimal flask
class _Req:
    form, files, _json = {}, {}, {}

    def get_json(self, force=False):
        return self._json


flask = types.ModuleType("flask")
flask.request = _Req()
flask.jsonify = lambda d=None, **k: d if d is not None else k
flask.render_template_string = lambda *a, **k: ""


class _BP:
    def __init__(self, *a, **k):
        pass

    def route(self, *a, **k):
        return lambda f: f


flask.Blueprint = _BP
sys.modules["flask"] = flask
wz = types.ModuleType("werkzeug")
wzu = types.ModuleType("werkzeug.utils")
wzu.secure_filename = lambda s: s
sys.modules["werkzeug"], sys.modules["werkzeug.utils"] = wz, wzu

import io, contextlib  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):
    import robot_controller  # noqa: E402
    import routes  # noqa: E402
import circuit_analyzer  # noqa: E402


class _SyncThread:  # run /build's background thread inline
    def __init__(self, target=None, daemon=None):
        self.target = target

    def start(self):
        self.target()


routes.threading = types.SimpleNamespace(Thread=_SyncThread)
robot_controller.time.sleep = lambda *_: None
# Servo calibration curve needs scipy; not relevant to the gate, so stub it.
robot_controller.interpolate_voltage_angle = lambda v, vm: 150.0

MAPPING = json.load(open(os.path.join(HOST, "mapping.json"), encoding="utf-8"))
REAL_POSITIONS = MAPPING["positions"]
REAL_INVENTORY = MAPPING["inventory"]


def set_inventory(inv):
    routes._load_inventory_from_mapping = lambda: copy.deepcopy(inv)
    robot_controller._refresh_positions_and_inventory = lambda: _refresh(inv)


def _refresh(inv, positions=None):
    robot_controller.positions = copy.deepcopy(positions or POSITIONS[0])
    robot_controller.inventory = copy.deepcopy(inv)
    return robot_controller.positions, robot_controller.inventory


POSITIONS = [REAL_POSITIONS]


# ------------------------------------------------------------- circuits
def circuit(parts, values=None, source=True, src_value="10V"):
    comps, nets = [], {}
    if source:
        comps.append({"ref": "V1", "type": "V", "value": src_value})
        nets["VCC"] = [{"ref": "V1", "pin": "1"}]
        nets["GND"] = [{"ref": "V1", "pin": "2"}]
    for i, (a, b) in enumerate(parts, start=1):
        comps.append({"ref": f"R{i}", "type": "R", "value": (values or {}).get(i, "100")})
        if a:
            nets.setdefault(a, []).append({"ref": f"R{i}", "pin": "1"})
        if b:
            nets.setdefault(b, []).append({"ref": f"R{i}", "pin": "2"})
    return {"components": comps, "nets": nets}


def run(netlist, force=True):
    """apply_designer_plan then build; returns (stage, message, n_moves)."""
    SERIAL_LOG.clear()
    SPOKEN.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        flask.request._json = {"netlist": netlist, "force": force}
        resp = _body(routes.apply_designer_plan())
        if resp.get("status") != "ok":
            return "plan", resp.get("message") or resp.get("status"), _moves()
        resp = _body(routes.build())
        if resp.get("status") != "ok":
            return "build-gate", resp.get("message"), _moves()
    done = any("Build complete" in s for s in SPOKEN)
    aborted = next((s for s in SPOKEN if s.startswith("Build aborted")), None)
    return ("built" if done else "robot-abort"), (aborted or "Build complete"), _moves()


def _body(r):
    return r[0] if isinstance(r, tuple) else r


def _moves():
    return sum(1 for c in SERIAL_LOG if c.startswith("MOVE"))


SERIES = [("VCC", "a"), ("a", "GND")]
FAULTS = [
    ("open circuit (dangling lead)", lambda: circuit([("VCC", "a"), ("a", "b")]), None),
    ("floating pin", lambda: circuit([("VCC", None), ("VCC", "GND")]), None),
    ("part shorted on itself", lambda: circuit([("VCC", "GND"), ("a", "a")]), None),
    ("0-ohm part across the supply", lambda: circuit([("VCC", "GND")], {1: "0"}), None),
    ("no power source (closed loop of resistors)",
     lambda: circuit([("VCC", "a"), ("a", "GND"), ("GND", "VCC")], source=False), None),
    ("Wheatstone bridge (not series-parallel)",
     lambda: circuit([("VCC", "a"), ("VCC", "b"), ("a", "b"), ("a", "GND"), ("b", "GND")]), None),
    ("ladder (cannot be placed on board)",
     lambda: circuit([("VCC", "a"), ("a", "GND"), ("a", "b"), ("b", "GND")]), None),
    ("R1 || (R2 + R3) (cannot be placed)", lambda: circuit([("VCC", "GND"), ("VCC", "m"), ("m", "GND")]), None),
    ("unreadable value '4x7'", lambda: circuit(SERIES, {1: "4x7"}), None),
    ("value not in stock, nothing within 5 %", lambda: circuit(SERIES, {1: "47k"}), None),
    ("stock exhausted (5 x 220 needed, 3 in trays)",
     lambda: circuit([("VCC", "GND")] * 5, {i: "220" for i in range(1, 6)}), None),
    ("row exhaustion (13 parts + jumper)", lambda: circuit([("VCC", "GND")] * 13), "big_inventory"),
    ("analyzer crashes", lambda: circuit(SERIES), "crash_analyzer"),
    ("ground jumper slot not calibrated", lambda: circuit(SERIES), "drop_gr_slots"),
    ("tray position missing (robot pre-flight)", lambda: circuit(SERIES), "drop_tray_pos"),
    ("motion error mid-build (no ACK)", lambda: circuit(SERIES), "nack_second_move"),
]


def main():
    results, failures = [], []
    for name, make, mode in FAULTS:
        set_inventory(REAL_INVENTORY)
        POSITIONS[0] = REAL_POSITIONS
        saved_core, saved_send = circuit_analyzer._analyze_topology_core, cnc.send_command
        if mode == "big_inventory":
            set_inventory({f"X{i}": {"type": "R", "value": "100", "count": 1} for i in range(20)})
        if mode == "crash_analyzer":
            circuit_analyzer._analyze_topology_core = lambda d: 1 / 0
        if mode == "drop_gr_slots":
            POSITIONS[0] = {k: v for k, v in REAL_POSITIONS.items() if not k.startswith("GR")}
            routes._load_positions_from_mapping = lambda: dict(POSITIONS[0])
        if mode == "drop_tray_pos":
            POSITIONS[0] = {k: v for k, v in REAL_POSITIONS.items() if not k.startswith("T")}
        if mode == "nack_second_move":
            state = {"n": 0}

            def flaky(ser, cmd):
                SERIAL_LOG.append(cmd.strip())
                if cmd.startswith("MOVE"):
                    state["n"] += 1
                    if state["n"] == 2:
                        return ["ERR"]
                return ["ACK"]
            robot_controller.send_command = flaky
        try:
            stage, msg, moves = run(make())
        finally:
            circuit_analyzer._analyze_topology_core = saved_core
            robot_controller.send_command = saved_send
            routes._load_positions_from_mapping = lambda: dict(REAL_POSITIONS)
        if mode == "nack_second_move":
            # The fault happens during motion, so moves > 0 is expected. What must
            # hold: the build aborts and never reports completion.
            ok = stage == "robot-abort"
        else:
            ok = moves == 0 and stage != "built"
        results.append((name, stage, moves, ok, msg))
        if not ok:
            failures.append(name)

    # positive control
    set_inventory(REAL_INVENTORY)
    c_stage, c_msg, c_moves = run(circuit([("VCC", "a"), ("a", "GND")], {1: "220", 2: "100"}))
    control_ok = c_stage == "built" and c_moves > 0
    if not control_ok:
        failures.append("positive control")

    print(f"{'fault':44s} {'stopped at':12s} {'MOVEs':>5s}  result")
    for name, stage, moves, ok, msg in results:
        print(f"{name:44s} {stage:12s} {moves:>5d}  {'PASS' if ok else 'FAIL'}   {str(msg)[:70]}")
    print(f"{'valid circuit 220 + 100 (control)':44s} {c_stage:12s} {c_moves:>5d}  {'PASS' if control_ok else 'FAIL'}")
    print("\n" + ("ALL PASS" if not failures else f"{len(failures)} FAILURE(S): {failures}"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
