"""Debug script to test flow execution."""
import json
import sqlite3

db = sqlite3.connect('data/companion.db')
row = db.execute('SELECT data FROM flows WHERE id=?', ('flow-main',)).fetchone()
flow = json.loads(row[0])

from ai_companion.graph_resolver import build_node_map, wire_edges, topological_sort, resolve_inputs, run_flow

nodes = flow['nodes']
edges = flow['edges']

# Start from the transform after join1
start_node = 'transformNode-1780736662431'

# Run the flow
results = run_flow(start_node, nodes, edges, {}, {})

print("\n=== RESULTS ===")
for nid, result in results.items():
    n = next((n for n in nodes if n['id'] == nid), None)
    label = n.get('data', {}).get('label', '?') if n else '?'
    ntype = n.get('type', '?') if n else '?'
    outputs = result.get('outputs', {})
    error = result.get('error')
    print(f"{label} ({ntype}) [{nid}]:")
    print(f"  outputs = {outputs}")
    if error:
        print(f"  ERROR = {error}")

# Check if transform got 22
if start_node in results:
    val = results[start_node].get('outputs', {})
    print(f"\nFinal transform outputs: {val}")
else:
    print(f"\nTransform '{start_node}' not in results!")
