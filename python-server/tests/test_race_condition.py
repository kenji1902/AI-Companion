"""
Test for race condition: compiled_flow() returns before branch threads complete.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler
import time

flow = {
  "nodes": [
    { "id": "t1", "type": "transformNode", "data": {"label": "t1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "import time; time.sleep(0.2); result = \"hello\""} },
    { "id": "s1", "type": "splitterNode", "data": {"label": "s1"}, "config": {"inputs": {"var1": {"type": "string"}}, "outputs": {"out1": {"type": "string"}, "out2": {"type": "string"}}} },
    { "id": "t2", "type": "transformNode", "data": {"label": "t2"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "t3", "type": "transformNode", "data": {"label": "t3"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "j1", "type": "joinNode", "data": {"label": "j1"}, "config": {"inputs": {"var1": {"type": "string"}, "var2": {"type": "string"}}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1 + var2"} },
    { "id": "o1", "type": "outputNode", "data": {"label": "o1"}, "config": {"outputs": {}} }
  ],
  "edges": [
    {"source": "s1", "sourceHandle": "out-out1", "target": "t2", "targetHandle": "var-var1"},
    {"source": "s1", "sourceHandle": "out-out2", "target": "t3", "targetHandle": "var-var1"},
    {"source": "t2", "sourceHandle": "out-out1", "target": "j1", "targetHandle": "var-var1"},
    {"source": "t3", "sourceHandle": "out-out1", "target": "j1", "targetHandle": "var-var2"},
    {"source": "t1", "sourceHandle": "out-out1", "target": "s1", "targetHandle": "var-var1"},
    {"source": "j1", "sourceHandle": "out-out1", "target": "o1", "targetHandle": "input"}
  ]
}

compiler = PipelineCompiler()
script = compiler.compile("o1", flow["nodes"], flow["edges"])
ns = {}
exec(script, ns)

t0 = time.time()
results = ns["compiled_flow"]()
elapsed = time.time() - t0

print(f"compiled_flow() returned in {elapsed:.3f}s (transform sleeps 0.2s)")
print(f"j1 in results: {'j1' in results}")
print(f"o1 in results: {'o1' in results}")
if "j1" in results:
    print(f"j1 outputs: {results['j1']['outputs']}")
    print(f"j1 error: {results['j1'].get('error')}")
if "o1" in results:
    print(f"o1 outputs: {results['o1']['outputs']}")
else:
    print("o1 NOT in results - RACE CONDITION!")

# Wait for threads to finish
time.sleep(1)
print(f"\nAfter 1s wait:")
print(f"j1 in results: {'j1' in results}")
print(f"o1 in results: {'o1' in results}")
if "o1" in results:
    print(f"o1 outputs: {results['o1']['outputs']}")
