"""Test the graph_utils module with the updated flow data (orphaned branch)."""
import sys
sys.path.insert(0, ".")
from ai_companion.graph_resolver import build_node_map, wire_edges
from ai_companion.graph_utils import find_all_reachable_nodes, get_execution_order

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
    { "id": "transformNode-1780767874830", "type": "transformNode", "label": "transform After join" },
    { "id": "outputNode-1780768494165", "type": "outputNode", "label": "output" }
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
    { "source": "joinNode-1780767760576", "sourceHandle": "out-result", "target": "transformNode-1780767874830", "targetHandle": "var-var2" },
    { "source": "transformNode-1780723881346", "sourceHandle": "out-out3", "target": "splitterNode-1780673998353", "targetHandle": "var-input4" },
    { "source": "splitterNode-1780673998353", "sourceHandle": "out-branch4", "target": "transformNode-1780767506550", "targetHandle": "default-input" },
    { "source": "llmNode-1780738499840", "sourceHandle": "output", "target": "outputNode-1780768494165", "targetHandle": "input" }
  ]
}

nodes = flow["nodes"]
edges = flow["edges"]

node_map = build_node_map(nodes)
wire_edges(node_map, edges)

# Test 1: From LLM Splitter
start_id = "splitterNode-1780733932138"
order = get_execution_order(start_id, node_map)

print(f"=== Execution order from '{start_id}' (LLM Splitter) ===")
for i, nid in enumerate(order):
    label = node_map[nid]["node"].get("label", "")
    ntype = node_map[nid]["node"].get("type", "")
    print(f"  {i+1}. {nid} ({label}) [{ntype}]")

# Check if orphaned branch is included
print()
separate_join_id = "joinNode-1780767760576"
transform_after_id = "transformNode-1780767874830"
print(f"Is '{separate_join_id}' (Separate Join) in order? {separate_join_id in order}")
print(f"Is '{transform_after_id}' (transform After join) in order? {transform_after_id in order}")

# Test 2: From output node (should include EVERYTHING)
order2 = get_execution_order("outputNode-1780768494165", node_map)
print()
print(f"=== Execution order from 'outputNode-1780768494165' (output) ===")
print(f"Total nodes: {len(order2)}")
print(f"Includes Separate Join: {'joinNode-1780767760576' in order2}")
print(f"Includes transform After join: {'transformNode-1780767874830' in order2}")
print(f"Includes all nodes: {len(order2) == len(nodes)}")

# Test 3: From first splitter
order3 = get_execution_order("splitterNode-1780673998353", node_map)
print()
print(f"=== Execution order from first splitter ===")
print(f"Total nodes: {len(order3)}")
print(f"Includes Separate Join: {'joinNode-1780767760576' in order3}")
print(f"Includes transform After join: {'transformNode-1780767874830' in order3}")
