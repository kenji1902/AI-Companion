"""Test that plan built from full order includes orphaned nodes."""
import sys
sys.path.insert(0, ".")
from ai_companion.graph_resolver import build_node_map, wire_edges, build_branch_tree
from ai_companion.graph_utils import get_execution_order

# Flow data from test_graph_utils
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

# Test from output node
start_id = "outputNode-1780768494165"
order = get_execution_order(start_id, node_map)
branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)

print(f"Order from output node: {len(order)} nodes")

# Build plan like routes.py
plan = []
for nid in order:
    if nid in splitter_nodes:
        plan.append({"type": "node", "node_id": nid})
        tree = branch_tree.get(nid)
        if tree:
            branches_plan = []
            for branch_entry in tree["branches"]:
                branches_plan.append({
                    "handle": branch_entry["handle"],
                    "nodes": list(branch_entry["nodes"]),
                    "join_node_id": branch_entry["join_node_id"],
                })
            plan.append({
                "type": "parallel_branches",
                "splitter_id": nid,
                "branches": branches_plan,
            })
    elif nid not in node_to_branch:
        plan.append({"type": "node", "node_id": nid})

print(f"\nPlan steps:")
for step in plan:
    if step["type"] == "node":
        label = node_map[step["node_id"]]["node"].get("label", "")
        print(f"  NODE {step['node_id']} ({label})")
    else:
        print(f"  PARALLEL splitter={step['splitter_id']}")

orphan_join = "joinNode-1780767760576"
orphan_transform = "transformNode-1780767874830"
print(f"\nSeparate Join in plan: {any(s.get('node_id')==orphan_join for s in plan if s['type']=='node')}")
print(f"transform After join in plan: {any(s.get('node_id')==orphan_transform for s in plan if s['type']=='node')}")

# Now run a mock execution
from ai_companion.graph_resolver import run_flow
results = run_flow(start_id, nodes, edges, {"plan": plan}, {})
print(f"\nResults: {len(results)} nodes")
for nid, r in results.items():
    label = node_map[nid]["node"].get("label", "")
    print(f"  {nid} ({label}): error={r.get('error')}")
