#!/usr/bin/env python3
"""
Cognitive Labot Control Panel (5-Axis)

UPDATED: Variable Voltage Knob (VK) mapping mode
- mapping.json now supports an additional key: "voltage_map": [{"v": <volts>, "a": <angle>}, ...]
"""

# --- I2C BUS ENV HINT ---
import os
os.environ["BLINKA_I2C_BUSNUM"] = "1"
# --- END HINT ---

try:
    import curses
except ImportError:
    curses = None

import serial
import json
import time
import traceback
import argparse
from typing import Optional, Dict, List

try:
    from smbus2 import SMBus
except ImportError:
    SMBus = None

# ---------------- Static config ----------------
READ_TIMEOUT = 0.3
WRITE_TIMEOUT = 0.5
POLL_INTERVAL = 0.15

SAFE_Z = 10.0

STEP_FAST = 10.0
STEP_SLOW = 2.0
STEP_PRECISE = 0.1

STEP_DEG = 5.0

DEFAULT_I2C_BUS = 1
SERVO_FRAME_US = 20000
SERVO_MIN_US = 500
SERVO_MAX_US = 2500
SERVO_MIN_ANGLE = 0
SERVO_MAX_ANGLE = 180

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
DEFAULT_MAPPING_FILE = os.path.join(SCRIPT_DIR, "mapping.json")
FALLBACK_DIR = os.path.join(os.path.expanduser("~"), ".cognitive_labot")
FALLBACK_MAPPING_FILE = os.path.join(FALLBACK_DIR, "mapping.json")
ACTIVE_MAPPING_FILE = DEFAULT_MAPPING_FILE

ROT_CHAN_GLOBAL = 0
GRIP_CHAN_GLOBAL = 1


# ---------------- Mapping file helpers ----------------
def _dir_writable(path: str) -> bool:
    try:
        d = os.path.dirname(path) or "."
        os.makedirs(d, exist_ok=True)
        test_path = os.path.join(d, ".tmp_write_test")
        with open(test_path, "w") as f:
            f.write("ok")
        os.remove(test_path)
        return True
    except Exception:
        return False

def ensure_mapping_file(stdscr=None):
    global ACTIVE_MAPPING_FILE
    if _dir_writable(DEFAULT_MAPPING_FILE):
        ACTIVE_MAPPING_FILE = DEFAULT_MAPPING_FILE
    else:
        try:
            os.makedirs(FALLBACK_DIR, exist_ok=True)
        except Exception as e:
            if stdscr:
                show_error_popup(stdscr, f"Fallback dir creation failed: {e}")
        ACTIVE_MAPPING_FILE = FALLBACK_MAPPING_FILE

    if not os.path.exists(ACTIVE_MAPPING_FILE):
        try:
            with open(ACTIVE_MAPPING_FILE, "w", encoding="utf-8") as f:
                json.dump({"positions": {}, "inventory": {}, "voltage_map": []}, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:
            if stdscr:
                show_error_popup(stdscr, f"Failed to create mapping file: {e}")

def load_mapping(stdscr=None) -> Dict:
    ensure_mapping_file(stdscr)
    try:
        with open(ACTIVE_MAPPING_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}

    if "positions" not in data or not isinstance(data.get("positions"), dict):
        data["positions"] = {}
    if "inventory" not in data or not isinstance(data.get("inventory"), dict):
        data["inventory"] = {}
    if "voltage_map" not in data or not isinstance(data.get("voltage_map"), list):
        data["voltage_map"] = []
    return data

def load_positions(stdscr=None) -> Dict:
    return load_mapping(stdscr).get("positions", {})

def _looks_like_tray_slot(name: str) -> bool:
    """Checks if the name matches the new Tray convention: T + Letter + Number (e.g., TA1, TF4)"""
    n = (name or "").strip().upper()
    if len(n) < 3:
        return False
    # Check if it starts with 'T' (Tray)
    if n[0] != "T":
        return False
    # Check if the second character is a letter (A-F)
    if not n[1].isalpha():
        return False
    # Check if the rest contains numbers
    return any(ch.isdigit() for ch in n[2:])

def _prompt_inventory_meta(stdscr, slot_name: str) -> Optional[Dict]:
    """Prompts sequentially for Type, Value, and Quantity"""
    stdscr.nodelay(False)
    try:
        # 1. Ask for Type
        comp_type = prompt_input(stdscr, "Component Type (e.g., R, C, D): ").strip().upper()
        if not comp_type:
            comp_type = "R"  # Default to R if you just hit Enter
            
        # 2. Ask for Value
        value = prompt_input(stdscr, "Component Value (e.g., 100, 1k, 10uF): ").strip()
        
        # 3. Ask for Count (Defaults to 10)
        count_str = prompt_input(stdscr, "Quantity (default 10): ").strip()
        try:
            count = int(count_str) if count_str else 10
        except ValueError:
            count = 10

        return {"type": comp_type, "value": value, "count": count}
    finally:
        stdscr.nodelay(True)


def save_position(name: str, pos5: dict, stdscr=None):
    ensure_mapping_file(stdscr)
    full_data = load_mapping(stdscr)

    full_data["positions"][name] = {
        "x": float(pos5["x"]),
        "y": float(pos5["y"]),
        "z": float(pos5["z"]),
        "rotation": float(pos5["rotation"]),
        "gripper": float(pos5["gripper"]),
    }

    if stdscr is not None and _looks_like_tray_slot(name):
        meta = _prompt_inventory_meta(stdscr, name)
        if isinstance(meta, dict):
            full_data["inventory"][name] = meta

    try:
        with open(ACTIVE_MAPPING_FILE, "w", encoding="utf-8") as f:
            json.dump(full_data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        return True, ACTIVE_MAPPING_FILE
    except Exception as e:
        if ACTIVE_MAPPING_FILE != FALLBACK_MAPPING_FILE:
            try:
                os.makedirs(FALLBACK_DIR, exist_ok=True)
                with open(FALLBACK_MAPPING_FILE, "w", encoding="utf-8") as f:
                    json.dump(full_data, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                return True, FALLBACK_MAPPING_FILE
            except Exception as e2:
                if stdscr:
                    show_error_popup(stdscr, f"Save failed: {e2}")
                return False, ACTIVE_MAPPING_FILE
        else:
            if stdscr:
                show_error_popup(stdscr, f"Save failed: {e}")
            return False, ACTIVE_MAPPING_FILE

def get_home_z(stdscr=None) -> float:
    positions = load_positions(stdscr)
    home = positions.get("home")
    if isinstance(home, dict):
        try:
            return float(home.get("z", 0.0))
        except Exception:
            return 0.0
    return 0.0


# ---------------- Serial helpers ----------------
def open_serial(stdscr, args):
    candidates = [args.port, "/dev/ttyACM0", "/dev/ttyACM1", "/dev/ttyACM2", "/dev/ttyUSB0", "/dev/ttyUSB1"]
    unique_candidates = []
    for c in candidates:
        if c not in unique_candidates:
            unique_candidates.append(c)

    last_err = None
    for port in unique_candidates:
        if not os.path.exists(port):
            continue
        try:
            ser = serial.Serial(
                port=port,
                baudrate=args.baud,
                timeout=READ_TIMEOUT,
                write_timeout=WRITE_TIMEOUT
            )
            time.sleep(0.1)
            ser.flushInput()
            print(f"[INFO] Successfully connected to CNC at {port}")
            return ser
        except Exception as e:
            last_err = e
            continue
            
    show_error_popup(stdscr, f"Serial open failed. Last error: {last_err}")
    return None

def send_command(ser, cmd):
    try:
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        ser.write(cmd.encode("ascii"))
        ser.flush()
    except Exception:
        return ["ERR SERIAL WRITE"]

    lines = []
    end_time = time.time() + 2.0
    while time.time() < end_time:
        raw = ser.readline()
        if not raw:
            time.sleep(0.01)
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if line:
            lines.append(line)
            break
    if not lines:
        lines.append("ERR NO RESPONSE")
    return lines

def is_busy_response(lines):
    return any("BUSY" in ln for ln in lines)

def wait_until_idle(ser, axis: str = "XY", stdscr=None, status_line=None):
    axis = (axis or "XY").upper()
    if axis == "Z":
        probe = "MOVE Z0 S1\n"
    else:
        probe = "MOVE X0 Y0 S1\n"

    while True:
        lines = send_command(ser, probe)
        if any(line.startswith("ACK") for line in lines):
            return True
        if any("BUSY" in line for line in lines):
            if stdscr and status_line is not None:
                status_line[0] = "Moving..."
                draw_status(stdscr, status_line[0])
            time.sleep(POLL_INTERVAL)
            continue
        time.sleep(POLL_INTERVAL)


# ---------------- PCA9685 smbus2 driver ----------------
class PCA9685Simple:
    MODE1 = 0x00
    PRESCALE = 0xFE
    LED0_ON_L = 0x06

    def __init__(self, bus_num: int, addr: int, freq_hz: int = 50):
        self.bus_num = bus_num
        self.addr = addr
        self.freq_hz = max(40, min(1000, int(freq_hz)))
        self.initialized = False
        self._init_device()

    def _write8(self, reg, val):
        with SMBus(self.bus_num) as bus:
            bus.write_byte_data(self.addr, reg, val & 0xFF)

    def _init_device(self):
        try:
            self._write8(self.MODE1, 0x00)
            time.sleep(0.01)
            self._write8(self.MODE1, 0x10)
            prescale = int(round(25_000_000.0 / (4096 * float(self.freq_hz))) - 1)
            self._write8(self.PRESCALE, prescale)
            self._write8(self.MODE1, 0x00)
            time.sleep(0.01)
            self._write8(self.MODE1, 0x21)
            self.initialized = True
        except Exception as e:
            self.initialized = False
            raise RuntimeError(f"PCA9685 init failed: {e}")

    def set_pwm_ticks(self, channel: int, on_tick: int, off_tick: int):
        if not self.initialized or not (0 <= channel < 16):
            return
        base = self.LED0_ON_L + 4 * channel
        with SMBus(self.bus_num) as bus:
            bus.write_i2c_block_data(self.addr, base, [
                on_tick & 0xFF, (on_tick >> 8) & 0x0F,
                off_tick & 0xFF, (off_tick >> 8) & 0x0F
            ])

    def pulse_us_to_ticks(self, us: int) -> int:
        frame_us = int(round(1_000_000.0 / float(self.freq_hz)))
        return max(0, min(4095, int(round((us / frame_us) * 4096))))

    def angle_to_ticks(self, angle: float) -> int:
        a = max(SERVO_MIN_ANGLE, min(SERVO_MAX_ANGLE, float(angle)))
        pulse_us = SERVO_MIN_US + (SERVO_MAX_US - SERVO_MIN_US) * (a / (SERVO_MAX_ANGLE - SERVO_MIN_ANGLE))
        return self.pulse_us_to_ticks(int(round(pulse_us)))

    def set_servo_angle(self, channel: int, angle: float):
        ticks = self.angle_to_ticks(angle)
        self.set_pwm_ticks(channel, 0, ticks)


def init_servos(args, stdscr=None) -> Optional[PCA9685Simple]:
    try:
        return PCA9685Simple(bus_num=DEFAULT_I2C_BUS, addr=args.pca_address, freq_hz=args.servo_freq)
    except Exception as e:
        if stdscr:
            show_error_popup(stdscr, f"PCA init failed: {e}")
        return None

def apply_servo_angles(pca: Optional[PCA9685Simple], rotation_deg: float, gripper_deg: float):
    rotation_deg = max(0.0, min(180.0, rotation_deg))
    gripper_deg = max(0.0, min(180.0, gripper_deg))
    if pca is not None:
        try:
            pca.set_servo_angle(ROT_CHAN_GLOBAL, rotation_deg)
            pca.set_servo_angle(GRIP_CHAN_GLOBAL, gripper_deg)
        except Exception:
            pass
    return rotation_deg, gripper_deg


# ---------------- Curses drawing ----------------
def center_text(stdscr, y, text, attr=0):
    max_y, max_x = stdscr.getmaxyx()
    x = max(0, (max_x - len(text)) // 2)
    stdscr.addstr(y, x, text[:max_x - 1], attr)

def clear_line(stdscr, y):
    stdscr.move(y, 0)
    stdscr.clrtoeol()

def draw_status(stdscr, status):
    clear_line(stdscr, 2)
    stdscr.addstr(2, 0, f"[STATUS: {status}]")

def show_error_popup(stdscr, message):
    if stdscr is None:
        print(f"[ERROR] {message}")
        time.sleep(2.0)
        return
    max_y, max_x = stdscr.getmaxyx()
    w = min(max_x - 4, max(60, len(message) + 4))
    h = 5
    y = (max_y - h) // 2
    x = (max_x - w) // 2
    win = curses.newwin(h, w, y, x)
    win.box()
    win.addstr(1, 2, "ERROR")
    win.addstr(2, 2, message[:w - 4])
    win.refresh()
    time.sleep(2.0)

def show_info_popup(stdscr, message, delay=1.2):
    if stdscr is None:
        print(f"[INFO] {message}")
        time.sleep(delay)
        return
    max_y, max_x = stdscr.getmaxyx()
    lines = message.splitlines()
    w = min(max_x - 4, max(40, max(len(line) for line in lines) + 4))
    h = min(10, 2 + len(lines))
    y = (max_y - h) // 2
    x = (max_x - w) // 2
    win = curses.newwin(h, w, y, x)
    win.box()
    row = 1
    for line in lines:
        if row >= h - 1:
            break
        win.addstr(row, 2, line[:w - 4])
        row += 1
    win.refresh()
    time.sleep(delay)

def prompt_input(stdscr, prompt):
    max_y, _ = stdscr.getmaxyx()
    clear_line(stdscr, max_y - 2)
    stdscr.addstr(max_y - 2, 0, prompt)
    stdscr.refresh()
    curses.echo()
    curses.flushinp()
    try:
        s = stdscr.getstr(max_y - 2, len(prompt), 80)
        return s.decode("utf-8").strip()
    finally:
        curses.noecho()

# ---------------- Jog Mode (5-axis) ----------------
def draw_jog_screen(stdscr, pos, step, status, args, servo_enabled, hint=""):
    stdscr.erase()
    center_text(stdscr, 0, "== JOG MODE (Press 'q' to Quit) ==")
    draw_status(stdscr, status)
    stdscr.addstr(4, 0, f"POSITION: X={pos['x']:.3f}  Y={pos['y']:.3f}  Z={pos['z']:.3f}  |  ROTATION={pos['rotation']:.1f}  GRIPPER={pos['gripper']:.1f}")
    stdscr.addstr(5, 0, f"STEP SIZE: {step:.3f} mm | Jog Feeds: XY={args.speed_xy} Z={args.speed_z}")
    stdscr.addstr(7, 0, "[CONTROLS]")
    stdscr.addstr(8, 0,  "Up/Down: X - / X +   (toward / away)")
    stdscr.addstr(9, 0,  "Left/Right: Y - / Y + (left / right)")
    stdscr.addstr(10, 0, "PageUp/PageDown: Z + / Z -")
    stdscr.addstr(11, 0, "[F]ast (10mm) | [S]low (1mm) | [P]recise (0.1mm)")
    stdscr.addstr(12, 0, "[<]/[>] Rotation - / + (5°)   [O]/[C] Gripper - / + (5°)")
    stdscr.addstr(13, 0, "[H]/[R] Home (X=Y=Z=0; R=90; G=70) | [V] Save Position | [q] Quit")
    stdscr.addstr(15, 0, f"Port: {args.port}  Baud: {args.baud}  Servos: {'ENABLED' if servo_enabled else 'DISABLED'}")
    stdscr.addstr(16, 0, f"RotChan={args.rot_chan} GripChan={args.grip_chan} Freq={args.servo_freq}Hz I2C=/dev/i2c-{DEFAULT_I2C_BUS}")
    if hint:
        stdscr.addstr(18, 0, hint)
    stdscr.refresh()

def jog_mode(stdscr, current_position, args, pca: Optional[PCA9685Simple]):
    ser = open_serial(stdscr, args)
    if ser is None:
        show_error_popup(stdscr, "STM32 Serial connection failed. Steppers disabled.")
        return

    ensure_mapping_file(stdscr)
    servo_enabled = (pca is not None)
    step_size = STEP_SLOW
    status = "Idle"
    status_line = [status]

    stdscr.nodelay(False)
    try:
        inp_xy = prompt_input(stdscr, f"Set XY jog feed (mm/min) [{args.speed_xy}]: ").strip()
        if inp_xy:
            try: args.speed_xy = max(1, int(float(inp_xy)))
            except ValueError: show_info_popup(stdscr, "Invalid XY value.")
        inp_z = prompt_input(stdscr, f"Set Z jog feed (mm/min) [{args.speed_z}]: ").strip()
        if inp_z:
            try: args.speed_z = max(1, int(float(inp_z)))
            except ValueError: show_info_popup(stdscr, "Invalid Z value.")
    finally:
        stdscr.nodelay(True)

    if servo_enabled:
        apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])

    while True:
        draw_jog_screen(stdscr, current_position, step_size, status, args, servo_enabled)
        try: ch = stdscr.getch()
        except curses.error: ch = -1

        if status == "Moving...":
            time.sleep(0.03)
            status = "Idle"
            continue
        if ch == -1:
            time.sleep(0.03)
            continue

        if ch in (ord('q'), ord('Q')): break
        if ch in (ord('f'), ord('F')): step_size = STEP_FAST; continue
        if ch in (ord('s'), ord('S')): step_size = STEP_SLOW; continue
        if ch in (ord('p'), ord('P')): step_size = STEP_PRECISE; continue

        if ch in (ord('h'), ord('H'), ord('r'), ord('R')):
            current_position["x"] = 0.0
            current_position["y"] = 0.0
            current_position["z"] = 0.0
            current_position["rotation"] = 90.0
            current_position["gripper"] = 70.0
            if servo_enabled: apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])
            continue

        if ch in (ord('v'), ord('V')):
            stdscr.nodelay(False)
            name = prompt_input(stdscr, "Enter name for this position: ")
            stdscr.nodelay(True)
            if name:
                ok, path_used = save_position(name, current_position, stdscr)
                if ok: show_info_popup(stdscr, f"Saved '{name}'\n{path_used}")
                else: show_error_popup(stdscr, "Save failed.")
            continue

        cmd = None
        axis_for_wait = "XY"
        if ch == curses.KEY_UP:
            cmd = f"MOVE X{int(round(-step_size / 2.0))} Y0 S{int(args.speed_xy / 2)}\n"
            current_position["x"] -= step_size
        elif ch == curses.KEY_DOWN:
            cmd = f"MOVE X{int(round(step_size / 2.0))} Y0 S{int(args.speed_xy / 2)}\n"
            current_position["x"] += step_size
        elif ch == curses.KEY_RIGHT:
            cmd = f"MOVE X0 Y{int(round(-step_size / 2.0))} S{int(args.speed_xy / 2)}\n"
            current_position["y"] -= step_size
        elif ch == curses.KEY_LEFT:
            cmd = f"MOVE X0 Y{int(round(step_size / 2.0))} S{int(args.speed_xy / 2)}\n"
            current_position["y"] += step_size
        elif ch == curses.KEY_NPAGE:
            cmd = f"MOVE Z{int(round(step_size / 2.0))} S{int(args.speed_z / 2)}\n"
            axis_for_wait = "Z"
            current_position["z"] += step_size
        elif ch == curses.KEY_PPAGE:
            cmd = f"MOVE Z{int(round(-step_size / 2.0))} S{int(args.speed_z / 2)}\n"
            axis_for_wait = "Z"
            current_position["z"] -= step_size

        if cmd:
            status = "Sending..."
            lines = send_command(ser, cmd)
            if any(line.startswith("ACK") for line in lines): status = "Idle"
            elif is_busy_response(lines):
                wait_until_idle(ser, axis=axis_for_wait, stdscr=stdscr, status_line=[None])
                status = "Idle"
            else:
                status = "Error"
                show_error_popup(stdscr, f"Controller error: {lines[0]}")
            continue

        if servo_enabled:
            if ch == ord('<'):
                current_position["rotation"] = max(0.0, min(180.0, current_position["rotation"] - STEP_DEG))
                apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])
            elif ch == ord('>'):
                current_position["rotation"] = max(0.0, min(180.0, current_position["rotation"] + STEP_DEG))
                apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])
            elif ch in (ord('o'), ord('O')):
                current_position["gripper"] = max(0.0, min(180.0, current_position["gripper"] + STEP_DEG))
                apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])
            elif ch in (ord('c'), ord('C')):
                current_position["gripper"] = max(0.0, min(180.0, current_position["gripper"] - STEP_DEG))
                apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])

    if ser:
        ser.close()

# ---------------- Run Sequence ----------------
def draw_run_menu(stdscr, positions, current_position):
    stdscr.erase()
    max_y, max_x = stdscr.getmaxyx()
    center_text(stdscr, 0, "== RUN SAVED SEQUENCE ==")
    stdscr.addstr(2, 0, f"Current: X={current_position['x']:.3f} Y={current_position['y']:.3f} Z={current_position['z']:.3f} | R={current_position['rotation']:.1f} G={current_position['gripper']:.1f}")
    stdscr.addstr(3, 0, "Saved Positions:")
    row = 4
    if not positions:
        stdscr.addstr(row, 0, "  (None saved)")
        row += 1
    else:
        for name, coords in positions.items():
            if row >= max_y - 3:
                stdscr.addstr(row, 0, "  ... (more positions hidden, maximize window to see all)")
                row += 1
                break
            x = coords.get("x", 0.0); y = coords.get("y", 0.0); z = coords.get("z", 0.0)
            r = coords.get("rotation", 90.0); g = coords.get("gripper", 70.0)
            line_text = f"  {name}: X={x:.3f} Y={y:.3f} Z={z:.3f} | R={r:.1f} G={g:.1f}"
            stdscr.addstr(row, 0, line_text[:max_x-1])
            row += 1
    stdscr.addstr(row + 1, 0, "Enter label, 'home', or 'X Y Z' (or 'q' to return): ")
    stdscr.refresh()

def run_sequence_mode(stdscr, current_position, args, pca: Optional[PCA9685Simple]):
    ser = open_serial(stdscr, args)
    if ser is None:
        show_error_popup(stdscr, "STM32 Serial connection failed.")
        return
    stdscr.nodelay(False)
    servo_enabled = (pca is not None)

    while True:
        positions = load_positions(stdscr)
        draw_run_menu(stdscr, positions, current_position)
        line = prompt_input(stdscr, "Target: ").strip()
        if line.lower() == 'q': break
        if not line: continue

        target = None
        target_is_home = False
        if line.lower() == "home":
            t = positions.get("home", {"x":0.0,"y":0.0,"z":0.0,"rotation":90.0,"gripper":70.0})
            target = {k: float(t.get(k, v)) for k, v in zip(["x","y","z","rotation","gripper"], [0.0,0.0,0.0,90.0,70.0])}
            target_is_home = True
        elif line in positions:
            t = positions[line]
            target = {k: float(t.get(k, v)) for k, v in zip(["x","y","z","rotation","gripper"], [0.0,0.0,0.0,90.0,70.0])}
        else:
            toks = line.split()
            if len(toks) == 3:
                try: target = {"x": float(toks[0]), "y": float(toks[1]), "z": float(toks[2]), "rotation": current_position["rotation"], "gripper": current_position["gripper"]}
                except ValueError: pass

        if target is None:
            show_error_popup(stdscr, "Invalid input.")
            continue

        z_up = get_home_z(stdscr)
        stdscr.erase()
        center_text(stdscr, 0, "Executing 5-axis sequence...")
        stdscr.refresh()

        dz_to_up = z_up - current_position["z"]
        if abs(dz_to_up) > 1e-6:
            lines = send_command(ser, f"MOVE Z{int(round(dz_to_up / 2.0))} S{int(args.speed_z / 2)}\n")
            wait_until_idle(ser, axis="Z", stdscr=stdscr, status_line=[None])
            current_position["z"] = z_up

        if servo_enabled:
            current_position["rotation"] = target["rotation"]
            apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])
            time.sleep(0.05)

        dx, dy = target["x"] - current_position["x"], target["y"] - current_position["y"]
        if int(round(dx)) != 0 or int(round(dy)) != 0:
            lines = send_command(ser, f"MOVE X{int(round(dx / 2.0))} Y{int(round(dy / 2.0))} S{int(args.speed_xy / 2)}\n")
            wait_until_idle(ser, axis="XY", stdscr=stdscr, status_line=[None])
            current_position["x"], current_position["y"] = target["x"], target["y"]

        if not target_is_home:
            dz_down = target["z"] - current_position["z"]
            if int(round(dz_down)) != 0:
                lines = send_command(ser, f"MOVE Z{int(round(dz_down / 2.0))} S{int(args.speed_z / 2)}\n")
                wait_until_idle(ser, axis="Z", stdscr=stdscr, status_line=[None])
                current_position["z"] = target["z"]

        if servo_enabled:
            current_position["gripper"] = target["gripper"]
            apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])

    if ser: ser.close()


# ---------------- Variable Voltage Knob Mapping Mode ----------------
# ---------------- Variable Voltage Knob Mapping Mode ----------------
def battery_mapper_mode(stdscr, pca: Optional[PCA9685Simple]):
    VK_SERVO_CHAN = 15
    current_vk_angle = 90.0

    stdscr.nodelay(True)
    try:
        ensure_mapping_file(stdscr)
        data = load_mapping(stdscr)
        if "voltage_map" not in data or not isinstance(data.get("voltage_map"), list):
            data["voltage_map"] = []

        # Send initial position to Channel 15
        if pca:
            pca.set_servo_angle(VK_SERVO_CHAN, current_vk_angle)

        while True:
            stdscr.erase()
            center_text(stdscr, 0, "== MAP VARIABLE VOLTAGE KNOB ==")
            stdscr.addstr(2, 0, f"Mapping file: {ACTIVE_MAPPING_FILE}")
            stdscr.addstr(3, 0, f"Current VK Servo Angle (Chan {VK_SERVO_CHAN}): {current_vk_angle:.1f} deg")
            stdscr.addstr(5, 0, "[CONTROLS]")
            stdscr.addstr(6, 0, "[K] / [L] : Adjust Servo -5° / +5°")
            stdscr.addstr(7, 0, "[V] : Record current angle with a voltage reading")
            stdscr.addstr(8, 0, "[D] : Delete point at current angle")
            stdscr.addstr(9, 0, "[C] : Clear all mapped points")
            stdscr.addstr(10, 0, "[Q] : Save and Quit")
            
            stdscr.addstr(12, 0, "Current mapped points (Voltage -> Angle):")
            row = 12
            if not data["voltage_map"]:
                stdscr.addstr(row, 0, "  (none)")
            else:
                pts = []
                for p in data["voltage_map"]:
                    try: pts.append((float(p.get("v")), float(p.get("a"))))
                    except Exception: continue
                pts.sort(key=lambda t: t[0])
                for v, a in pts[:max(0, (stdscr.getmaxyx()[0] - 15))]:
                    stdscr.addstr(row, 0, f"  {v:g} V  ->  {a:g} deg")
                    row += 1

            stdscr.refresh()

            try: ch = stdscr.getch()
            except curses.error: ch = -1

            if ch == -1:
                time.sleep(0.05)
                continue

            if ch in (ord('q'), ord('Q')):
                cleaned = []
                for p in data["voltage_map"]:
                    try: cleaned.append({"v": float(p.get("v")), "a": float(p.get("a"))})
                    except Exception: continue
                cleaned.sort(key=lambda d: d["v"])
                data["voltage_map"] = cleaned
                try:
                    with open(ACTIVE_MAPPING_FILE, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
                        f.flush()
                        os.fsync(f.fileno())
                    show_info_popup(stdscr, "Saved voltage_map. Exiting mapper.", delay=1.0)
                except Exception as e:
                    show_error_popup(stdscr, f"Failed to save voltage_map: {e}")
                break

            elif ch in (ord('c'), ord('C')):
                data["voltage_map"] = []
            
            elif ch in (ord('k'), ord('K')):
                current_vk_angle = max(0.0, current_vk_angle - 5.0)
                if pca: pca.set_servo_angle(VK_SERVO_CHAN, current_vk_angle)
            
            elif ch in (ord('l'), ord('L')):
                current_vk_angle = min(180.0, current_vk_angle + 5.0)
                if pca: pca.set_servo_angle(VK_SERVO_CHAN, current_vk_angle)

            elif ch in (ord('v'), ord('V')):
                stdscr.nodelay(False)
                inp = prompt_input(stdscr, "Enter Measured Voltage (e.g. 3.3): ").strip()
                stdscr.nodelay(True)
                if inp:
                    try: 
                        v_val = float(inp)
                        # Overwrite if the SAME ANGLE already exists, OR if the SAME VOLTAGE exists 
                        # (Cubic Splines will crash if two different angles report the exact same voltage)
                        data["voltage_map"] = [
                            p for p in data["voltage_map"] 
                            if p.get("a") != current_vk_angle and p.get("v") != v_val
                        ]
                        # Append the new reading
                        data["voltage_map"].append({"v": v_val, "a": current_vk_angle})
                    except Exception:
                        show_info_popup(stdscr, "Invalid voltage. Must be a number.")
                        
            elif ch in (ord('d'), ord('D')):
                old_len = len(data["voltage_map"])
                data["voltage_map"] = [p for p in data["voltage_map"] if p.get("a") != current_vk_angle]
                if len(data["voltage_map"]) < old_len:
                    show_info_popup(stdscr, f"Deleted point at {current_vk_angle} deg.", delay=0.8)
                else:
                    show_info_popup(stdscr, f"No point mapped at {current_vk_angle} deg.", delay=0.8)
    finally:
        stdscr.nodelay(True)


# ---------------- Main menus ----------------
def draw_main_menu(stdscr, args, current_position, servo_enabled):
    stdscr.erase()
    center_text(stdscr, 0, "== COGNITIVE LABOT CONTROL PANEL ==")
    center_text(stdscr, 2, "1. Calibrate / Jog")
    center_text(stdscr, 3, "2. Run Saved Sequence")
    center_text(stdscr, 4, "3. Quit")
    center_text(stdscr, 5, "4. Map Variable Voltage Knob")  # NEW
    stdscr.addstr(7, 0, f"Current Pos: X={current_position['x']:.3f} Y={current_position['y']:.3f} Z={current_position['z']:.3f} | R={current_position['rotation']:.1f} G={current_position['gripper']:.1f}")
    stdscr.addstr(8, 0, f"Defaults: XY={args.speed_xy} Z={args.speed_z} Port={args.port} Servos={'ENABLED' if servo_enabled else 'DISABLED'}")
    center_text(stdscr, 10, "Select option (1-4):")  # UPDATED
    stdscr.refresh()


def main(stdscr, args):
    global ROT_CHAN_GLOBAL, GRIP_CHAN_GLOBAL
    ROT_CHAN_GLOBAL = args.rot_chan
    GRIP_CHAN_GLOBAL = args.grip_chan

    pca = None if args.no_servo else init_servos(args, stdscr)
    servo_enabled = (pca is not None)

    current_position = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": 90.0, "gripper": 70.0}
    if servo_enabled:
        apply_servo_angles(pca, current_position["rotation"], current_position["gripper"])

    curses.curs_set(0)
    stdscr.keypad(True)
    curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)

    while True:
        draw_main_menu(stdscr, args, current_position, servo_enabled)
        ch = stdscr.getch()
        if ch == ord('1'):
            jog_mode(stdscr, current_position, args, pca)
        elif ch == ord('2'):
            run_sequence_mode(stdscr, current_position, args, pca)
        elif ch == ord('3') or ch in (ord('q'), ord('Q')):
            break
        elif ch == ord('4'):
            battery_mapper_mode(stdscr, pca)

    stdscr.erase()
    center_text(stdscr, 2, "Exiting Cognitive Labot Control Panel...")
    stdscr.refresh()
    time.sleep(0.8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Cognitive Labot Control Panel (5-axis) with PCA9685 servo control via smbus2."
    )
    parser.add_argument("--port", default="/dev/ttyACM0", help="Serial port for STM32 (default /dev/ttyACM0)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default 115200)")
    parser.add_argument("--speed_xy", type=int, default=800, help="Default XY jog feed (mm/min)")
    parser.add_argument("--speed_z", type=int, default=500, help="Default Z jog feed (mm/min)")
    parser.add_argument("--rot_chan", type=int, default=0, help="PCA9685 channel for rotation servo")
    parser.add_argument("--grip_chan", type=int, default=1, help="PCA9685 channel for gripper servo")
    parser.add_argument("--servo_freq", type=int, default=50, help="PWM frequency for servos (Hz)")
    parser.add_argument("--pca_address", type=lambda x: int(x, 0), default=0x40, help="I2C address of PCA9685 (default 0x40)")
    parser.add_argument("--no-servo", action="store_true", help="Disable servo control (run in 3-axis mode)")

    args = parser.parse_args()

    try:
        curses.wrapper(main, args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as e:
        print("Fatal error:", e)
        traceback.print_exc()
