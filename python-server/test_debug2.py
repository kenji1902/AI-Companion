"""Debug edges for test transform."""
import json
import sqlite3

db = sqlite3.connect('data/companion.db')
row = db.execute('SELECT data FROM flows WHERE id=?', ('flow-main',)).fetchone()
flow = json.loads(row[0])

edges = flow['edges']

# Find edges to/from test transform (1780736662431)
print("=== Edges for test transform ===")
for e in edges:
    target = e.get('target', '')
    source = e.get('source', '')
    if '1780736662431' in target or '1780736662431' in source:
        print(f"  {source} -> {target}")
        print(f"    sh: {e.get('sourceHandle')}  th: {e.get('targetHandle')}")

# Find edges to/from the join (1780678299323)
print("\n=== Edges for join1 ===")
for e in edges:
    target = e.get('target', '')
    source = e.get('source', '')
    if '1780678299323' in target or '1780678299323' in source:
        print(f"  {source} -> {target}")
        print(f"    sh: {e.get('sourceHandle')}  th: {e.get('targetHandle')}")

# Check graph
from ai_companion.graph_resolver import build_node_map, wire_edges
node_map = build_node_map(flow['nodes'])
wire_edges(node_map, edges)
entry = node_map.get('transformNode-1780736662431')
print(f"\nTest transform upstream edges: {len(entry['upstream_edges'])}")
for e in entry['upstream_edges']:
    print(f"  {e['source']} -> {e['target']}")

entry2 = node_map.get('joinNode-1780678299323')
print(f"\nJoin upstream edges: {len(entry2['upstream_edges'])}")
for e in entry2['upstream_edges']:
    print(f"  {e['source']} -> {e['target']}")
