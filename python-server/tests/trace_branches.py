"""Trace exactly which nodes run when clicking LLM Splitter."""
import sys
sys.path.insert(0, ".")
from ai_companion.graph_resolver import (
    build_node_map, wire_edges, build_branch_tree,
    topological_sort, build_execution_plan, build_input_schemas
)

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
    { "source": "llmNode-1780738499840", "sourceHandle": "output", "target": "outputNode-1780768494165", "targetHandle": "input" },
    { "source": "transformNode-1780767874830", "sourceHandle": "out-out1", "target": "splitterNode-1780733932138", "targetHandle": "var-input5" }
  ]
}

nodes = flow["nodes"]
edges = flow["edges"]

node_map = build_node_map(nodes)
wire_edges(node_map, edges)
input_schemas = build_input_schemas(node_map)
branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)

llm_splitter_id = "splitterNode-1780733932138"
plan, _ = build_execution_plan(llm_splitter_id, nodes, edges, node_map=node_map,
                                branch_tree=branch_tree, node_to_branch=node_to_branch,
                                splitter_nodes=splitter_nodes, join_nodes=join_nodes,
                                input_schemas=input_schemas)

print("=== Execution Plan ===")
for step in plan:
    if step["type"] == "node":
        nid = step["node_id"]
        entry = node_map[nid]
        print(f"  NODE: {nid} ({entry['node'].get('label', '')})")
    elif step["type"] == "parallel_branches":
        print(f"  PARALLEL: {step['splitter_id']} ({node_map[step['splitter_id']]['node'].get('label', '')})")
        for b in step["branches"]:
            print(f"    Branch handle={b['handle']}, join={b['join_node_id']}")
            for bnid in b["nodes"]:
                entry = node_map[bnid]
                print(f"      {bnid} ({entry['node'].get('label', '')})")

# Now check if fire-and-forget branch is included
print()
print("=== Fire-and-forget branch analysis ===")
splitter1_id = "splitterNode-1780673998353"
tree = branch_tree.get(splitter1_id)
if tree:
    for b in tree["branches"]:
        print(f"Branch handle={b['handle']}:")
        print(f"  nodes: {b['nodes']}")
        print(f"  join_node_id: {b['join_node_id']}")
        
fire_and_forget_nodes = set()
for b in tree["branches"]:
    if b["handle"] == "out-branch4":
        fire_and_forget_nodes = b["nodes"]
        print(f"\nFire-and-forget branch nodes: {fire_and_forget_nodes}")
        print(f"  Includes Separate Join? {'joinNode-1780767760576' in fire_and_forget_nodes}")
        print(f"  Includes transform After join? {'transformNode-1780767874830' in fire_and_forget_nodes}")
