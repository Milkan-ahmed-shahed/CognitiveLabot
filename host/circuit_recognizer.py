from collections import defaultdict
import circuit_library

def _check_single_loop(data):
    comp_to_nets = defaultdict(set)
    for net_id, nodes in data['nets'].items():
        for node in nodes:
            comp_to_nets[node['ref']].add(net_id)
    if not all(len(nets) == 2 for nets in comp_to_nets.values()): return False
    if not all(len(nodes) == 2 for nodes in data['nets'].values()): return False
    return True

def _check_diode_bridge(data):
    diodes = [c['ref'] for c in data['components'] if c['ref'].startswith('D')]
    if len(diodes) != 4: return False
    anode_map = defaultdict(list)
    cathode_map = defaultdict(list)
    for net_id, nodes in data['nets'].items():
        for node in nodes:
            if node['ref'] in diodes:
                if str(node['pin']) == '1': cathode_map[net_id].append(node['ref']) # Cathode
                elif str(node['pin']) == '2': anode_map[net_id].append(node['ref']) # Anode
    has_anode_junction = any(len(refs) == 2 for refs in anode_map.values())
    has_cathode_junction = any(len(refs) == 2 for refs in cathode_map.values())
    return has_anode_junction and has_cathode_junction

def _check_has_one_diode(data):
    diodes = [c['ref'] for c in data['components'] if c['ref'].startswith('D')]
    return len(diodes) == 1

def recognize(data, library=None):
    if library is None:
        library = circuit_library.load_library()

    # Calculate actual component counts in the current circuit
    actual_counts = {}
    for c in data.get('components', []):
        ref = str(c.get('ref', '')).upper()
        raw_type = str(c.get('type', ref[0] if ref else '')).upper()
        
        # --- BULLETPROOF NORMALIZATION: Catch B, BT, V, VK ---
        if ref.startswith("BT") or ref.startswith("B") or ref.startswith("VK") or ref.startswith("V") or raw_type in ["BT", "B", "VK", "V"]:
            ctype = "V"
        else:
            ctype = ref[0] if ref else raw_type
            
        if ctype != 'GND' and ctype != 'G':
            actual_counts[ctype] = actual_counts.get(ctype, 0) + 1
            
    for circuit in library:
        fp = circuit.get('fingerprint', {})
        
        # 1. Check exact component counts (for user-saved circuits)
        if 'component_counts' in fp:
            if actual_counts != fp['component_counts']:
                continue # Counts don't match, skip to next

        # 2. Check topology rules (for built-in advanced circuits)
        rules = fp.get('topology_rules', [])
        rules_passed = True
        for rule in rules:
            if rule == "is_single_loop" and not _check_single_loop(data): rules_passed = False; break
            if rule == "is_diode_bridge" and not _check_diode_bridge(data): rules_passed = False; break
            if rule == "has_one_diode" and not _check_has_one_diode(data): rules_passed = False; break
        
        if rules_passed:
            return { "name": circuit['name'], "description": circuit['description'] }

    return None
