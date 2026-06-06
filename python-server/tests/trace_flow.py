"""Trace which nodes are upstream from 'LLM Splitter'."""
import json
import sys
sys.path.insert(0, ".")
from ai_companion.graph_resolver import build_node_map, wire_edges, topological_sort

# The flow data
flow = {
  "nodes": [
    { "id": "transformNode-1780584610512", "type": "transformNode", "label": "transform3" },
    { "id": "transformNode-1780584657560", "type": "transformNode", "label": "transform1" },
    { "id": "transformNode-1780655343535", "type": "transformNode", "label": "transform2" },
    { "id": "splitterNode-1780673998353", "type": "splitterNode", "label": "splitter" },
    { "id": "joinNode-1780678299323", "type": "joinNode", "label": "join" },
    { "id": "transformNode-1780680740970", "type": "transformNode", "label": "transform4" },
    { "id": "transformNode-1780723881346", "type": "transformNode", "label": "transform" },
    { "id": "splitterNode-1780733932138", "type": "splitterNode", "label": "LLM Splitter" },
    { "id": "joinNode-1780734042584", "type": "joinNode", "label": "join" },
    { "id": "llmNode-1780735055472", "type": "llmNode", "label": "llm" },
    { "id": "llmNode-1780735241312", "type": "llmNode", "label": "llm" },
    { "id": "llmNode-1780735242370", "type": "llmNode", "label": "llm" },
    { "id": "transformNode-1780738341433", "type": "transformNode", "label": "transform" },
    { "id": "llmNode-1780738499840", "type": "llmNode", "label": "llm" },
    { "id": "llmNode-1780740190759", "type": "llmNode", "label": "llm" },
    { "id": "transformNode-1780767506550", "type": "transformNode", "label": "transform" },
    { "id": "joinNode-1780767760576", "type": "joinNode", "label": "Separate Join" },
    { "id": "transformNode-1780767874830", "type": "transformNode", "label": "transform After join" }
  ],
  "edges": [
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-out1", "target": "transformNode-1780584657560", "targetHandle": "var-var1" },
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-out1", "target": "transformNode-1780680740970", "targetHandle": "var-var1" },
    { "source": "transformNode-1780680740970", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var2" },
    { "source": "transformNode-1780584657560", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var1" },
    { "source": "transformNode-1780723881346", "sourceHandle": "out-out1", "target": "splitterNode-1780673998353", "targetHandle": "var-var1" },
    { "source": "transformNode-1780723881346", "sourceHandle": "out-out2", "target": "splitterNode-1780673998353", "targetHandle": "var-var2" },
    { "source": "transformNode-1780723881346", "sourceHandle": "out-out3", "target": "splitterNode-1780673998353", "targetHandle": "var-var3" },
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-out2", "target": "transformNode-1780655343535", "targetHandle": "var-var1" },
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-out3", "target": "transformNode-1780584610512", "targetHandle": "var-var1" },
    { "source": "transformNode-1780655343535", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var3" },
    { "source": "transformNode-1780584610512", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var4" },
    { "source": "splitterNode-1780733932138", "sourceHandle": "out-branch1", "target": "llmNode-1780735241312", "targetHandle": "var-var1" },
    { "source": "llmNode-1780735242370", "sourceHandle": "output", "target": "joinNode-1780734042584", "targetHandle": "var-var2" },
    { "source": "llmNode-1780735241312", "sourceHandle": "output", "target": "joinNode-1780734042584", "targetHandle": "var-var1" },
    { "source": "joinNode-1780678299323", "sourceHandle": "out-result", "target": "splitterNode-1780733932138", "targetHandle": "var-input1" },
    { "source": "joinNode-1780678299323", "sourceHandle": "out-result", "target": "splitterNode-1780733932138", "targetHandle": "var-input2" },
    { "source": "splitterNode-1780733932138", "sourceHandle": "out-branch3", "target": "transformNode-1780738341433", "targetHandle": "var-var1" },
    { "source": "transformNode-1780738341433", "sourceHandle": "out-out1", "target": "joinNode-1780734042584", "targetHandle": "var-var3" },
    { "source": "joinNode-1780734042584", "sourceHandle": "out-out1", "target": "llmNode-1780738499840", "targetHandle": "var-var1" },
    { "source": "joinNode-1780734042584", "sourceHandle": "out-out2", "target": "llmNode-1780738499840", "targetHandle": "var-var2" },
    { "source": "joinNode-1780734042584", "sourceHandle": "out-out3", "target": "llmNode-1780738499840", "targetHandle": "var-var3" },
    { "source": "joinNode-1780678299323", "sourceHandle": "out-result", "target": "splitterNode-1780733932138", "targetHandle": "var-input3" },
    { "source": "splitterNode-1780733932138", "sourceHandle": "out-branch4", "target": "llmNode-1780740190759", "targetHandle": "var-var1" },
    { "source": "joinNode-1780678299323", "sourceHandle": "out-result", "target": "splitterNode-1780733932138", "targetHandle": "var-input4" },
    { "source": "llmNode-1780740190759", "sourceHandle": "output", "target": "joinNode-1780734042584", "targetHandle": "var-var4" },
    { "source": "joinNode-1780734042584", "sourceHandle": "out-out4", "target": "llmNode-1780738499840", "targetHandle": "var-var4" },
    { "source": "splitterNode-1780733932138", "sourceHandle": "out-branch2", "target": "llmNode-1780735242370", "targetHandle": "var-var1" },
    { "source": "transformNode-1780767506550", "sourceHandle": "out-out1", "target": "joinNode-1780767760576", "targetHandle": "var-branch_output_1" },
    { "source": "joinNode-1780678299323", "sourceHandle": "out-result", "target": "transformNode-1780767874830", "targetHandle": "var-var1" },
    { "source": "joinNode-1780767760576", "sourceHandle": "out-result", "target": "transformNode-1780767874830", "targetHandle": "var-var2" },
    { "source": "transformNode-1780723881346", "sourceHandle": "out-out3", "target": "splitterNode-1780673998353", "targetHandle": "var-input4" },
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-branch4", "target": "transformNode-1780767506550", "targetHandle": "default-input" }
  ]
}

nodes = flow["nodes"]
edges = flow["edges"]

node_map = build_node_map(nodes)
wire_edges(node_map, edges)

# Start from LLM Splitter
llm_splitter_id = "splitterNode-1780733932138"
upstream_order = topological_sort(llm_splitter_id, node_map)

print(f"=== Upstream nodes from '{llm_splitter_id}' (LLM Splitter) ===")
print()
print("Execution order (upstream-first):")
for i, nid in enumerate(upstream_order):
    entry = node_map[nid]
    ntype = entry["node"]["type"]
    label = entry["node"].get("label", "")
    print(f"  {i+1}. {nid} ({label})  [{ntype}]")

# Check if Separate Join or transform After join are upstream
separate_join_id = "joinNode-1780767760576"
transform_after_id = "transformNode-1780767874830"
llm_id = "llmNode-1780735055472"

print()
print(f"Is '{separate_join_id}' (Separate Join) upstream of LLM Splitter? {separate_join_id in upstream_order}")
print(f"Is '{transform_after_id}' (transform After join) upstream of LLM Splitter? {transform_after_id in upstream_order}")
print(f"Is '{llm_id}' (llm) upstream of LLM Splitter? {llm_id in upstream_order}")

# Also check what's the furthest upstream that LLM Splitter depends on
print()
print("=== Reverse: which nodes has LLM Splitter as upstream of them? ===")
downstream_ids = set()
stack = [llm_splitter_id]
while stack:
    nid = stack.pop()
    entry = node_map.get(nid)
    if entry:
        for edge in entry["downstream_edges"]:
            tgt = edge["target"]
            if tgt not in downstream_ids:
                downstream_ids.add(tgt)
                stack.append(tgt)

for nid in sorted(downstream_ids, key=lambda x: upstream_order.index(x) if x in upstream_order else 999):
    entry = node_map[nid]
    label = entry["node"].get("label", "")
    print(f"  {nid} ({label})")
