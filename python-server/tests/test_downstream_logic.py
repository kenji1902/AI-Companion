"""
Test the downstream-of-join logic.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import build_node_map, wire_edges, _identify_splitters, collect_branch_nodes
from ai_companion.graph_utils import find_all_reachable_nodes

flow = {
  "nodes": [
    { "id": "transform-1", "type": "transformNode", "data": {"label": "transform1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": 'result = "from_t1"'} },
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

node_map = build_node_map(flow["nodes"])
wire_edges(node_map, flow["edges"])
splitters = _identify_splitters(node_map)

branch_set = set()
for sid in splitters:
    entry = node_map.get(sid)
    if entry:
        for edge in entry["downstream_edges"]:
            sub = collect_branch_nodes(edge["target"], node_map, {sid}, stop_at_join=True)
            branch_set.update(sub)

for nid, entry in node_map.items():
    if entry["node"].get("type") == "joinNode":
        down = find_all_reachable_nodes(nid, node_map, exclude_start=True)
        branch_set.update(down)
        print(f"Join {nid} downstream: {down}")

print(f"Final branch_set: {branch_set}")
