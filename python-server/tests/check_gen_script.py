"""
Check the generated script for output-1.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler

flow = {
  "nodes": [
    { "id": "transform-1", "type": "transformNode", "data": {"label": "transform1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": 'result = "hello"'} },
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

c = PipelineCompiler()
s = c.compile("output-1", flow["nodes"], flow["edges"])

# Find all lines mentioning output-1
print("=== Lines mentioning output-1 ===")
for i, line in enumerate(s.split("\n")):
    if "output-1" in line:
        print(f"  Line {i}: {line.strip()}")
