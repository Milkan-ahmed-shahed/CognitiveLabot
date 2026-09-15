from collections import defaultdict
import re

def parse_value(val_str, comp_type):
    """Converts a string like '10k' or '10uF' into a float for math."""
    val_str = str(val_str).lower().strip().replace(' ', '')
    if not val_str: return 0.0
    
    # Strip unit letters (f, u, k, m, r, v)
    num_str = "".join([c for c in val_str if c.isdigit() or c in ".-"])
    if not num_str: return 0.0
    
    val = float(num_str)
    
    if comp_type == 'R':
        if 'k' in val_str: val *= 1000.0
        if 'm' in val_str and 'mhz' not in val_str: val *= 1000000.0
    elif comp_type == 'C':
        if 'u' in val_str or 'μ' in val_str: val *= 1e-6
        if 'n' in val_str: val *= 1e-9
        if 'p' in val_str: val *= 1e-12
        if 'm' in val_str and not 'hz' in val_str: val *= 1e-3
        
    return val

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

def analyze_topology(data):
    comps = data.get('components', [])
    nets = data.get('nets', {})
    
    # Track physical values
    values = {}
    types = {}
    for c in comps:
        ref = c['ref']
        ctype = str(c.get('type', ref[0])).upper()
        types[ref] = ctype
        values[ref] = parse_value(c.get('value', '0'), ctype)

    for net_id, nodes in nets.items():
        if len(nodes) == 1:
            return {'is_simple': False, 'description': f"Circuit Error: {nodes[0]['ref']} has an open connection."}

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
            return {'is_simple': False, 'description': f"Circuit Error: {ref} has floating or unconnected pins!"}
            
        nets_set = set(pin_nets.values())
        # --- NEW SHORT CIRCUIT CHECK ---
        # If multiple pins are connected to the same net
        if len(nets_set) < len(pin_nets):
            return {'is_simple': False, 'description': f"Circuit Error: CRITICAL DANGER: Short circuit detected! Both terminals of {ref} are connected together."}
            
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
        return {'is_simple': False, 'description': 'No valid power source found.'}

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
            return {'is_simple': False, 'description': "Circuit Error: CRITICAL DANGER: Rail-to-Rail Short circuit detected! The power rails are shorted together."}
        
        desc = ", and ".join(steps) + f". The total equivalent {'resistance' if final_type == 'R' else 'capacitance'} is {readable_val}."
        
        # Remove parentheses for clean TTS speaking
        clean_desc = desc.replace("(", "").replace(")", "")
        return {'is_simple': True, 'description': clean_desc, 'raw_value': readable_val}

    return {'is_simple': False, 'description': "The circuit is too complex to simplify. Check your wiring."}
