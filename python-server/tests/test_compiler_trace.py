"""
Test tracing: understand what compiler.py does with splitter+join nodes.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import (
    build_node_map, wire_edges, build_input_schemas,
    topological_sort_of_set, _identify_splitters, collect_branch_nodes
)
from ai_companion.graph_utils import find_all_reachable_nodes

flow = {
  "nodes": [
    { "id": "transform-1", "type": "transformNode", "data": {"label": "transform1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = input1"} },
    { "id": "splitter-1", "type": "splitterNode", "data": {"label": "splitter"}, "config": {"inputs": {"var1": {"type": "string"}}, "outputs": {"out1": {"type": "string"}, "out2": {"type": "string"}}} },
    { "id": "transform-2", "type": "transformNode", "data": {"label": "transform2"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "transform-3", "type": "transformNode", "data": {"label": "transform3"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "join-1", "type": "joinNode", "data": {"label": "join"}, "config": {"inputs": {"var1": {"type": "string"}, "var2": {"type": "string"}}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1 + var2"} },
    { "id": "output-1", "type": "outputNode", "data": {"label": "output"}, "config": {"outputs": {}} }
  ],
  "edges": [
    {"source": "splitter-1", "sourceHandle": "out-out1", "target": "transform-2", "targetHandle": "var-var1"},
    {"source": "splitter-1", "sourceHandle": "out-out2", "target": "transform-3", "targetHandle": "var-var1"},
    {"source": "transform-2", "sourceHandle": "out-out1", "target": "join-1", "targetHandle": "var-var1"},
    {"source": "transform-3", "sourceHandle": "out-out1", "target": "join-1", "targetHandle": "var-var2"},
    {"source": "transform-1", "sourceHandle": "out-out1", "target": "splitter-1", "targetHandle": "var-var1"},
    {"source": "join-1", "sourceHandle": "out-out1", "target": "output-1", "targetHandle": "input"}
  ]
}

nodes = flow["nodes"]
edges = flow["edges"]

node_map = build_node_map(nodes)
wire_edges(node_map, edges)
input_schemas = build_input_schemas(node_map)
splitter_nodes = _identify_splitters(node_map)

all_reachable = find_all_reachable_nodes("output-1", node_map)
all_order = topological_sort_of_set(all_reachable, node_map)

print("=== All reachable ===")
print(sorted(all_reachable))
print()
print("=== All order ===")
print(all_order)
print()

branch_nodes_set = set()
for sid in splitter_nodes:
    entry = node_map.get(sid)
    if entry:
        for edge in entry["downstream_edges"]:
            branch_subnodes = collect_branch_nodes(edge["target"], node_map, {sid})
            print("  Branch from %s: %s" % (edge["target"], branch_subnodes))
            branch_nodes_set.update(branch_subnodes)

print()
print("=== Branch nodes set ===")
print(branch_nodes_set)
print()

parent_order = [nid for nid in all_order if nid not in branch_nodes_set]
print("=== Parent order ===")
print(parent_order)
print()

print("=== key insight ===")
print('join-1 in branch_nodes_set?', 'join-1' in branch_nodes_set)
print("join ends up in parent_order (main thread), not in branch functions")
print("This means EACH branch thread stops before the join,")
print("and the join runs on the main thread AFTER all branch threads finish.")
