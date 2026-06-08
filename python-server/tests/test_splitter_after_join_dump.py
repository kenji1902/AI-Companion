"""
Test: Splitter node AFTER a join node.
Generates and dumps the full compiled Python script.

Flow:
  input-1 -> transform-1 -> splitter-1 -> transform-2 -> join-1 -> splitter-2 -> transform-4 -> output-1
                                        \-> transform-3 ->/                    \-> transform-5 -> output-2

Only the executing branch thread from join-1 reaches splitter-2.
splitter-2 must spawn its OWN sub-branch threads for transform-4 and transform-5,
and those threads must be joined before the outer branch returns.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler

flow = {
  "nodes": [
    { "id": "input-1", "type": "inputNode", "data": {"label": "Input"}, "config": {"fields": [{"name": "text", "type": "text", "default": "hello"}]} },
    { "id": "transform-1", "type": "transformNode", "data": {"label": "T1"}, "config": {
        "inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = text or ''"
    } },
    { "id": "splitter-1", "type": "splitterNode", "data": {"label": "Splitter1"}, "config": {
        "inputs": {"v": {"type": "text"}}, "outputs": {"a": {"type": "text"}, "b": {"type": "text"}}
    } },
    { "id": "transform-2", "type": "transformNode", "data": {"label": "T2"}, "config": {
        "inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = (text or '') + ' world'"
    } },
    { "id": "transform-3", "type": "transformNode", "data": {"label": "T3"}, "config": {
        "inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = (text or '') + ' foo'"
    } },
    { "id": "join-1", "type": "joinNode", "data": {"label": "Join"}, "config": {
        "inputs": {"v1": {"type": "text"}, "v2": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = (v1 or '') + ' + ' + (v2 or '')"
    } },
    { "id": "splitter-2", "type": "splitterNode", "data": {"label": "Splitter2"}, "config": {
        "inputs": {"v": {"type": "text"}}, "outputs": {"a": {"type": "text"}, "b": {"type": "text"}}
    } },
    { "id": "transform-4", "type": "transformNode", "data": {"label": "T4"}, "config": {
        "inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = (text or '') + ' branchA'"
    } },
    { "id": "transform-5", "type": "transformNode", "data": {"label": "T5"}, "config": {
        "inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
        "code": "result = (text or '') + ' branchB'"
    } },
    { "id": "output-1", "type": "outputNode", "data": {"label": "O1"}, "config": {"fields": [{"name": "result", "type": "text"}]} },
    { "id": "output-2", "type": "outputNode", "data": {"label": "O2"}, "config": {"fields": [{"name": "result", "type": "text"}]} }
  ],
  "edges": [
    {"source": "input-1", "sourceHandle": "output", "target": "transform-1", "targetHandle": "var-input_1"},
    {"source": "transform-1", "sourceHandle": "out1", "target": "splitter-1", "targetHandle": "var-v"},
    {"source": "splitter-1", "sourceHandle": "out-a", "target": "transform-2", "targetHandle": "var-input_1"},
    {"source": "splitter-1", "sourceHandle": "out-b", "target": "transform-3", "targetHandle": "var-input_1"},
    {"source": "transform-2", "sourceHandle": "out1", "target": "join-1", "targetHandle": "var-v1"},
    {"source": "transform-3", "sourceHandle": "out1", "target": "join-1", "targetHandle": "var-v2"},
    {"source": "join-1", "sourceHandle": "out1", "target": "splitter-2", "targetHandle": "var-v"},
    {"source": "splitter-2", "sourceHandle": "out-a", "target": "transform-4", "targetHandle": "var-input_1"},
    {"source": "splitter-2", "sourceHandle": "out-b", "target": "transform-5", "targetHandle": "var-input_1"},
    {"source": "transform-4", "sourceHandle": "out1", "target": "output-1", "targetHandle": "var-input_1"},
    {"source": "transform-5", "sourceHandle": "out1", "target": "output-2", "targetHandle": "var-input_1"}
  ]
}

compiler = PipelineCompiler()
script = compiler.compile("output-1", flow["nodes"], flow["edges"])

# Save for inspection
with open("tests/gen_splitter_after_join_dump.py", "w") as f:
    f.write(script)

# Print only the key business logic (skip preamble)
lines = script.split('\n')
print("=" * 70)
print("COMPILED PIPELINE SCRIPT")
print("=" * 70)

# Find where branch functions start
start_idx = 0
for i, line in enumerate(lines):
    if line.startswith('def _run_branch_'):
        start_idx = i
        break

# Print everything from branch functions onward
for line in lines[start_idx:]:
    print(line)
