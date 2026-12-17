from collections import defaultdict
import re

import values as values_mod

# Explicit result codes. Callers gate on status == STATUS_OK and nothing else;
# matching on description text (the previous approach) let "too complex" and
# "no power source" results through the build gate.
STATUS_OK = "OK"                      # fully reduced series-parallel circuit
STATUS_FAULT = "FAULT"                # open, floating pin, short, unreadable value
STATUS_NOT_REDUCIBLE = "NOT_REDUCIBLE"  # e.g. bridge networks
STATUS_NO_SOURCE = "NO_SOURCE"
STATUS_ERROR = "ERROR"                # the analyzer itself failed

def parse_value(val_str, comp_type):
    """Numeric value of a component, via the project-wide parser in values.py.

    Returns None when the value cannot be read. (The old local parser returned
    0.0, and read "4k7" as 47 kOhm while the synthesizer read it as 4.7 kOhm.)
    """
    return values_mod.parse_value(val_str, comp_type)

def format_value(val, comp_type):
    """Converts a float back into a readable string for the TTS."""
    if comp_type == 'R':
        if val >= 1000000: return f"{val/1000000:.1f} mega ohms"
        if val >= 1000: return f"{val/1000:.1f} kilo ohms"
        return f"{val:.1f} ohms"
    elif comp_type == 'C':
        if val < 1e-9: return f"{val*1e12:.1f} pico farads"
        if val < 1e-6: return f"{val*1e9:.1f} nano farads"
        if val < 1e-3: return f"{val*1e6:.1f} micro farads"
        return f"{val*1e3:.1f} milli farads"
    return f"{val:.1f}"

def _analyze_topology_core(data):
    comps = data.get('components', [])
    nets = data.get('nets', {})
    
    # Track physical values
    values = {}
    types = {}
    for c in comps:
        ref = c['ref']
        ctype = str(c.get('type', ref[0])).upper()
        types[ref] = ctype
        if ctype[:1] in ('V', 'B'):
            continue  # source value is a voltage setpoint, not used in reduction
        parsed_val = parse_value(c.get('value', ''), ctype)
        if parsed_val is None and ctype[:1] in ('R', 'C'):
            return {'status': STATUS_FAULT, 'is_simple': False,
                    'description': f"Circuit Error: cannot read the value '{c.get('value', '')}' of {ref}."}
        values[ref] = parsed_val if parsed_val is not None else 0.0

    for net_id, nodes in nets.items():
        if len(nodes) == 1:
            return {'status': STATUS_FAULT, 'is_simple': False, 'description': f"Circuit Error: {nodes[0]['ref']} has an open connection."}

    comp_to_nets = {}
    for c in comps:
        ref = c['ref']
        ctype = str(c.get('type', ref[0])).upper()
        
        pin_nets = {}
        for net_name, nodes in nets.items():
            for node in nodes:
                if node['ref'] == ref:
                    pin = str(node.get('pin', ''))
                    pin_nets[pin] = net_name
                    
        # Check for open circuit / floating pins
        expected_pins = 3 if ctype in ('Q', 'U', 'RV') else 2
        if len(pin_nets) < expected_pins:
            return {'status': STATUS_FAULT, 'is_simple': False, 'description': f"Circuit Error: {ref} has floating or unconnected pins!"}
            
        nets_set = set(pin_nets.values())
        # --- NEW SHORT CIRCUIT CHECK ---
        # If multiple pins are connected to the same net
        if len(nets_set) < len(pin_nets):
            return {'status': STATUS_FAULT, 'is_simple': False, 'description': f"Circuit Error: CRITICAL DANGER: Short circuit detected! Both terminals of {ref} are connected together."}
            
        comp_to_nets[ref] = nets_set

    rails = None
    power_ref = None
    for c in comps:
        r = c['ref'].upper()
        if r.startswith(('BT', 'V')):
            if r in comp_to_nets and len(comp_to_nets[r]) == 2:
                power_ref = r
                rails = set(comp_to_nets[r])
                break

    if rails is None:
        return {'status': STATUS_NO_SOURCE, 'is_simple': False, 'description': 'No valid power source found.'}

    if power_ref in comp_to_nets:
        del comp_to_nets[power_ref]
    
    net_to_comps = defaultdict(set)
    for cre, nset in comp_to_nets.items():
        for n in nset: net_to_comps[n].add(cre)
    
    steps = []
    final_type = 'R' # Default to Resistor text
    
    while True:
        changed = False
        items = list(comp_to_nets.items())
        
        # PARALLEL
        for i in range(len(items)):
            a, nets_a = items[i]
            found = False
            for j in range(i + 1, len(items)):
                b, nets_b = items[j]
                if nets_a == nets_b and len(nets_a) == 2:
                    new_ref = f"({a} || {b})"
                    steps.append(f"{a} is in parallel with {b}")
                    
                    ctype = types.get(a, 'R')
                    final_type = ctype
                    val_a = values.get(a, 0)
                    val_b = values.get(b, 0)
                    
                    if ctype == 'R':
                        new_val = (val_a * val_b) / (val_a + val_b) if (val_a + val_b) != 0 else 0
                    elif ctype == 'C':
                        new_val = val_a + val_b # Capacitors add in parallel
                    else:
                        new_val = 0
                        
                    values[new_ref] = new_val
                    types[new_ref] = ctype
                    
                    comp_to_nets[new_ref] = set(nets_a)
                    for n in list(nets_a):
                        net_to_comps[n].discard(a); net_to_comps[n].discard(b); net_to_comps[n].add(new_ref)
                    del comp_to_nets[a]; del comp_to_nets[b]
                    
                    changed = found = True
                    break
            if found: break
        if changed: continue

        # SERIES
        found_series = False
        for net, comps_here in list(net_to_comps.items()):
            if net in rails: continue
            if len(comps_here) == 2:
                a, b = list(comps_here)
                new_ref = f"({a} + {b})"
                steps.append(f"{a} is in series with {b}")
                
                ctype = types.get(a, 'R')
                final_type = ctype
                val_a = values.get(a, 0)
                val_b = values.get(b, 0)
                
                if ctype == 'R':
                    new_val = val_a + val_b # Resistors add in series
                elif ctype == 'C':
                    new_val = (val_a * val_b) / (val_a + val_b) if (val_a + val_b) != 0 else 0
                else:
                    new_val = 0
                    
                values[new_ref] = new_val
                types[new_ref] = ctype
                
                new_nets = (comp_to_nets[a] | comp_to_nets[b]) - {net}
                for net_ in comp_to_nets[a]: net_to_comps[net_].discard(a)
                for net_ in comp_to_nets[b]: net_to_comps[net_].discard(b)
                comp_to_nets[new_ref] = set(new_nets)
                for net_ in new_nets: net_to_comps[net_].add(new_ref)
                del comp_to_nets[a]; del comp_to_nets[b]
                
                changed = found_series = True
                break
        if not changed: break

    if len(comp_to_nets) == 1 and next(iter(comp_to_nets.values())) == rails:
        final_comp = list(comp_to_nets.keys())[0]
        final_val = values.get(final_comp, 0)
        readable_val = format_value(final_val, final_type)
        
        if final_type != 'C' and final_val < 0.001:
            return {'status': STATUS_FAULT, 'is_simple': False, 'description': "Circuit Error: CRITICAL DANGER: Rail-to-Rail Short circuit detected! The power rails are shorted together."}
        
        desc = ", and ".join(steps) + f". The total equivalent {'resistance' if final_type == 'R' else 'capacitance'} is {readable_val}."
        
        # Remove parentheses for clean TTS speaking
        clean_desc = desc.replace("(", "").replace(")", "")
        return {'status': STATUS_OK, 'is_simple': True, 'description': clean_desc, 'raw_value': readable_val, 'equivalent_value': final_val}

    return {'status': STATUS_NOT_REDUCIBLE, 'is_simple': False, 'description': "The circuit is too complex to simplify. Check your wiring."}


def analyze_topology(data):
    """Analyze a parsed netlist. Never raises.

    Always returns a dict with 'status' (one of the STATUS_* codes),
    'is_simple' and 'description'. Any internal exception becomes
    STATUS_ERROR so that a crashing analyzer blocks the build instead of
    letting it through.
    """
    try:
        result = _analyze_topology_core(data or {})
    except Exception as e:  # fail closed
        return {'status': STATUS_ERROR, 'is_simple': False,
                'description': f"Circuit Error: analysis failed ({type(e).__name__}: {e})."}
    result.setdefault('status', STATUS_OK if result.get('is_simple') else STATUS_ERROR)
    return result


def is_buildable(analysis) -> bool:
    """The single gate predicate used by every build path."""
    return isinstance(analysis, dict) and analysis.get('status') == STATUS_OK
