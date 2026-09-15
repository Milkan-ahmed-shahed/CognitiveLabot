import os
import json

LIB_FILE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "circuit_library.json")

DEFAULT_LIBRARY = [
    {
        "name": "Full-Wave Bridge Rectifier",
        "description": "Uses four diodes in a bridge topology to convert full AC input to DC. Notice how the diodes direct the current so it always flows the same way through the load.",
        "fingerprint": {
            "topology_rules": ["is_diode_bridge"]
        }
    },
    {
        "name": "Half-Wave Rectifier",
        "description": "Uses a single diode to allow only one half-cycle of an AC waveform to pass, blocking the other half. It creates a pulsing DC output.",
        "fingerprint": {
            "topology_rules": ["is_single_loop", "has_one_diode"]
        }
    }
]

def load_library():
    """Loads the library from JSON, or creates it with defaults if missing."""
    if not os.path.exists(LIB_FILE):
        save_library(DEFAULT_LIBRARY)
    try:
        with open(LIB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return DEFAULT_LIBRARY

def save_library(library_data):
    """Saves the library array to the JSON file."""
    with open(LIB_FILE, "w", encoding="utf-8") as f:
        json.dump(library_data, f, indent=4)
