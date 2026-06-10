"""
Compile the saved flow from the database into a standalone Python script.
Usage: python compile_saved_flow.py [flow_id] [start_node_id]

If no arguments, defaults to flow-main with auto-detected start node.
"""

import sys
import json
import sqlite3
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'python-server'))
from ai_companion.compiler import PipelineCompiler

# Config
DB_PATH = os.path.join(os.path.dirname(__file__), 'python-server', 'data', 'companion.db')
FLOW_ID = sys.argv[1] if len(sys.argv) > 1 else 'flow-main'
START_NODE_ID = sys.argv[2] if len(sys.argv) > 2 else None
OUTPUT_FILE = sys.argv[3] if len(sys.argv) > 3 else f'compiled_{FLOW_ID}.py'

# Load flow from DB
conn = sqlite3.connect(DB_PATH)
row = conn.execute('SELECT data FROM flows WHERE id=?', (FLOW_ID,)).fetchone()
conn.close()

if not row:
    print(f"Flow '{FLOW_ID}' not found in {DB_PATH}")
    sys.exit(1)

flow = json.loads(row[0])
nodes = flow.get('nodes', [])
edges = flow.get('edges', [])

print(f"Loaded flow: {FLOW_ID}")
print(f"  Nodes: {len(nodes)}")
print(f"  Edges: {len(edges)}")

# Auto-detect start node if not specified
if START_NODE_ID is None:
    # Find the last output node or last join in the flow
    output_nodes = [n['id'] for n in nodes if n['type'] == 'outputNode']
    if output_nodes:
        START_NODE_ID = output_nodes[-1]
        print(f"  Auto-detected start node: {START_NODE_ID} (last output)")
    else:
        START_NODE_ID = nodes[-1]['id']
        print(f"  Auto-detected start node: {START_NODE_ID} (last node)")

# List all node types for reference
print(f"\n  Start node: {START_NODE_ID}")
print(f"\n  All nodes:")
for n in nodes:
    label = n.get('data', {}).get('label', '?')
    print(f"    [{n['type']}] {n['id']} ({label})")

try:
    compiler = PipelineCompiler()
    script = compiler.compile(START_NODE_ID, nodes, edges)
except Exception as e:
    print(f"\nError during compilation: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

with open(OUTPUT_FILE, 'w') as f:
    f.write(script)

print(f"\nCompiled script written to: {OUTPUT_FILE}")
print(f"  Script size: {len(script)} chars, {len(script.splitlines())} lines")
print(f"\nTo run: python {OUTPUT_FILE}")
