"""
values.py
Single component-value parser shared by the analyzer and the synthesizer.

Before this module existed, circuit_analyzer and cognitive_synthesizer each had
their own parser and they disagreed: "4k7" was read as 4700 ohm by one and
47000 ohm by the other. Every module now calls parse_value() from here.

Accepted resistor notations (case-insensitive, spaces ignored, optional
"ohm"/"ohms"/"Ω" suffix):
    100, 100R, 100ohm, 4.7k, 4k7, 470R, 1M, 2M2, 1meg, R47 (0.47 ohm)
Capacitor notations:
    10u, 10uF, 4u7, 100n, 22p, 1mF
Returns None when the string cannot be read, so callers can refuse the
circuit instead of silently using 0.
"""

import re
from typing import Optional

_R_MULT = {"": 1.0, "r": 1.0, "k": 1e3, "m": 1e6, "meg": 1e6, "g": 1e9}
_C_MULT = {"": 1.0, "f": 1.0, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "n": 1e-9, "p": 1e-12}


def _clean(s) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def parse_resistance(value) -> Optional[float]:
    v = _clean(value)
    v = re.sub(r"(ohms?|Ω|ω)$", "", v)
    if not v:
        return None
    # Infix notation: 4k7, 2m2, 470r, r47
    m = re.fullmatch(r"(\d*)(r|k|meg|m|g)(\d*)", v)
    if m and (m.group(1) or m.group(3)):
        whole = m.group(1) or "0"
        frac = m.group(3) or "0"
        return float(f"{whole}.{frac}") * _R_MULT[m.group(2)]
    # Plain or suffixed: 100, 4.7k, 1M, 1meg
    m = re.fullmatch(r"(\d*\.?\d+)(r|k|meg|m|g)?", v)
    if m:
        return float(m.group(1)) * _R_MULT[m.group(2) or ""]
    return None


def parse_capacitance(value) -> Optional[float]:
    v = _clean(value)
    if v.endswith("f") and len(v) > 1 and not v[-2].isdigit():
        v = v[:-1]  # 10uf -> 10u (but keep a bare "f" multiplier for "1f")
    if not v:
        return None
    m = re.fullmatch(r"(\d+)(m|u|µ|μ|n|p)(\d+)", v)  # 4u7
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * _C_MULT[m.group(2)]
    m = re.fullmatch(r"(\d*\.?\d+)(f|m|u|µ|μ|n|p)?", v)
    if m:
        return float(m.group(1)) * _C_MULT[m.group(2) or ""]
    return None


def parse_value(value, comp_type: str) -> Optional[float]:
    t = str(comp_type or "").upper()[:1]
    if t == "R":
        return parse_resistance(value)
    if t == "C":
        return parse_capacitance(value)
    m = re.match(r"\s*(-?\d*\.?\d+)", str(value or ""))
    return float(m.group(1)) if m else None


def format_resistance(ohms: float) -> str:
    if ohms >= 1e6:
        return f"{round(ohms / 1e6, 3):g}M"
    if ohms >= 1e3:
        return f"{round(ohms / 1e3, 3):g}k"
    return f"{round(ohms, 3):g}"
