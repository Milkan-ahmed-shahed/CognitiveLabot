# netlist_parser.py
import re
from collections import defaultdict

def parse(netlist_filepath):
    """
    Reads a KiCad netlist file and returns a rich data structure.
    This version has the definitive fix for parsing node connections.
    """
    try:
        with open(netlist_filepath, 'r') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Error: Netlist file not found at {netlist_filepath}")
        return None

    # --- 1. Parse Components ---
    components_list = []
    comp_section_match = re.search(r'\(\s*components(.*?)\(\s*libparts', content, re.DOTALL)
    if comp_section_match:
        comp_text = comp_section_match.group(1)
        comp_chunks = comp_text.split('(comp ')[1:]
        for chunk in comp_chunks:
            ref_m = re.search(r'\(ref\s+"?([A-Za-z0-9_]+)"?\)', chunk)
            val_m = re.search(r'\(value\s+"?([^"]+)"?\)', chunk)
            if ref_m:
                components_list.append({
                    'ref': ref_m.group(1),
                    'value': val_m.group(1).strip() if val_m else ''
                })

    # --- 2. Parse Nets ---
    nets_map = {}
    nets_section_match = re.search(r'\(\s*nets(.*)', content, re.DOTALL)
    if nets_section_match:
        nets_text = nets_section_match.group(1)
        net_chunks = nets_text.split('(net ')[1:]
        for nchunk in net_chunks:
            name_m = re.search(r'\(name\s+"([^"]+)"\)', nchunk)
            if not name_m:
                continue
            net_name = name_m.group(1)
            nets_map[net_name] = []
            
            node_chunks = nchunk.split('(node ')[1:]
            for node_chunk in node_chunks:
                # --- THIS WAS THE BUG. THE REGEX NOW CORRECTLY LOOKS FOR QUOTES ---
                ref_m = re.search(r'\(ref\s+"([A-Za-z0-9_]+)"\)', node_chunk)
                pin_m = re.search(r'\(pin\s+"([A-Za-z0-9_]+)"\)', node_chunk)
                
                if ref_m and pin_m:
                    nets_map[net_name].append({
                        'ref': ref_m.group(1),
                        'pin': pin_m.group(1)
                    })

    # --- 3. Normalize Net Names ---
    normalized_nets = {}
    net_name_map = {}
    i = 1
    for name, nodes in nets_map.items():
        nid = f"N{i}"
        net_name_map[name] = nid
        normalized_nets[nid] = nodes
        i += 1
    
    # --- 4. Count Components by Prefix ---
    counts = defaultdict(int)
    for c in components_list:
        m = re.match(r'([A-Za-z]+)', c['ref'])
        if m:
            counts[m.group(1).upper()] += 1

    return {
        'components': components_list,
        'nets': normalized_nets,
        'counts': dict(counts),
        'net_name_map': net_name_map
    }
