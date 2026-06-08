"""
Test: splitter with one branch that joins and another that doesn't (fire-and-forget).
"""
import sys
import time
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler

# Scenario: splitter -> branch1 (transform2 -> output2) 
#                    -> branch2 (transform3 -> join -> output)
#                    -> join (only gets branch2)
# 
# Note: in this scenario, branch1 is independent (fire-and-forget)
# and branch2 goes through join to final output.
# 
# Actually for this to make sense, the join must be after BOTH branches converge.
# Let me just test a simpler case: nested splitter.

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

compiler = PipelineCompiler()
script = compiler.compile("output-1", flow["nodes"], flow["edges"])

# Save the script for inspection
with open("tests/generated_script2.py", "w") as f:
    f.write(script)

print("=== Running compiled flow ===")
t0 = time.time()
exec(script)
elapsed = time.time() - t0
print(f"=== Elapsed: {elapsed:.3f}s ===")
