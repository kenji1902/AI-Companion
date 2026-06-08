"""Check the structure around output-1 lines in generated script."""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler

flow = {
    "nodes": [
        {"id": "transform-1", "type": "transformNode", "data": {"label": "t1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = \"hello\""}},
        {"id": "splitter-1", "type": "splitterNode", "data": {"label": "s1"}, "config": {"inputs": {"v": {"type": "string"}}, "outputs": {"o1": {"type": "string"}, "o2": {"type": "string"}}}},
        {"id": "transform-2", "type": "transformNode", "data": {"label": "t2"}, "config": {"inputs": {}, "outputs": {"o1": {"type": "string"}}, "code": "result = v"}},
        {"id": "transform-3", "type": "transformNode", "data": {"label": "t3"}, "config": {"inputs": {}, "outputs": {"o1": {"type": "string"}}, "code": "result = v"}},
        {"id": "join-1", "type": "joinNode", "data": {"label": "j1"}, "config": {"inputs": {"v1": {"type": "string"}, "v2": {"type": "string"}}, "outputs": {"o1": {"type": "string"}}, "code": "result = v1 + v2"}},
        {"id": "output-1", "type": "outputNode", "data": {"label": "o1"}, "config": {"outputs": {}}}
    ],
    "edges": [
        {"source": "splitter-1", "sourceHandle": "out-o1", "target": "transform-2", "targetHandle": "var-v"},
        {"source": "splitter-1", "sourceHandle": "out-o2", "target": "transform-3", "targetHandle": "var-v"},
        {"source": "transform-2", "sourceHandle": "out-o1", "target": "join-1", "targetHandle": "var-v1"},
        {"source": "transform-3", "sourceHandle": "out-o1", "target": "join-1", "targetHandle": "var-v2"},
        {"source": "transform-1", "sourceHandle": "out-o1", "target": "splitter-1", "targetHandle": "var-v"},
        {"source": "join-1", "sourceHandle": "out-o1", "target": "output-1", "targetHandle": "input"}
    ]
}
c = PipelineCompiler()
s = c.compile("output-1", flow["nodes"], flow["edges"])
lines = s.split("\n")

# Show context around each join-related section
print("=== Context around join-1 in first branch function ===")
for i in range(250, 300):
    if i < len(lines):
        print(f"{i}: {lines[i]}")

print("\n=== Context around join-1 in second branch function ===")
for i in range(300, 350):
    if i < len(lines):
        print(f"{i}: {lines[i]}")
