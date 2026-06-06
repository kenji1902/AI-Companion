"""Debug splitter input resolution."""
from ai_companion.graph_resolver import resolve_inputs_fast, build_node_map, wire_edges, build_input_schemas
from ai_companion.nodes import get_executor

nodes = [
    {"id": "input-1", "type": "inputNode", "data": {}, "config": {"description": "10"}},
    {"id": "splitter-1", "type": "splitterNode", "data": {}, "config": {
        "inputs": {"val": {}},
        "outputs": {"main": {}, "side": {}}
    }},
    {"id": "main-transform", "type": "transformNode", "data": {}, "config": {
        "code": "result = int(x) * 2",
        "inputs": {"x": {"default": "0"}},
        "outputs": {"result": {}}
    }},
    {"id": "side-transform", "type": "transformNode", "data": {}, "config": {
        "code": "result = int(x) * 100",
        "inputs": {"x": {"default": "0"}},
        "outputs": {"result": {}}
    }},
]
edges = [
    {"source": "input-1", "sourceHandle": "output", "target": "splitter-1", "targetHandle": "val"},
    {"source": "splitter-1", "sourceHandle": "out-main", "target": "main-transform", "targetHandle": "var-x"},
    {"source": "splitter-1", "sourceHandle": "out-side", "target": "side-transform", "targetHandle": "var-x"},
]

node_map = build_node_map(nodes)
wire_edges(node_map, edges)

print("splitter-1 downstream:")
for e in node_map["splitter-1"]["downstream_edges"]:
    print(f'  {e["source"]} ({e.get("sourceHandle")}) -> {e["target"]} ({e.get("targetHandle")})')

schemas = build_input_schemas(node_map)
print()
print("main-transform schemas:", schemas["main-transform"])
print("side-transform schemas:", schemas["side-transform"])

# Simulate splitter output
results = {
    "input-1": {"outputs": {"output": "10"}},
    "splitter-1": {"outputs": {"result": {"val": "10"}}},
}

inputs_main = resolve_inputs_fast("main-transform", schemas, results)
inputs_side = resolve_inputs_fast("side-transform", schemas, results)
print()
print("Inputs to main-transform:", inputs_main)
print("Inputs to side-transform:", inputs_side)

# The fix: source_handle is 'out-main' but splitter only outputs 'result'
# We need resolve_inputs_fast to fallback to common keys (output, result) 
# when the specific source_handle doesn't exist in outputs
