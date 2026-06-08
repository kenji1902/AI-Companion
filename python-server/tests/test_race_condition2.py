"""
Test for race condition with longer sleeps.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler
import time

flow = {
  "nodes": [
    { "id": "t1", "type": "transformNode", "data": {"label": "t1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = \"hello\""} },
    { "id": "s1", "type": "splitterNode", "data": {"label": "s1"}, "config": {"inputs": {"var1": {"type": "string"}}, "outputs": {"out1": {"type": "string"}, "out2": {"type": "string"}}} },
    { "id": "t2", "type": "transformNode", "data": {"label": "t2"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "import time; time.sleep(1); result = var1"} },
    { "id": "t3", "type": "transformNode", "data": {"label": "t3"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "import time; time.sleep(1); result = var1"} },
    { "id": "j1", "type": "joinNode", "data": {"label": "j1"}, "config": {"inputs": {"var1": {"type": "string"}, "var2": {"type": "string"}}, "outputs": {"out1": {"type": "string"}}, "code": "import time; time.sleep(0.5); result = var1 + var2"} },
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

# Test 1: Check immediately after compiled_flow() returns
t0 = time.time()
results = ns["compiled_flow"]()
elapsed = time.time() - t0

print(f"compiled_flow() returned in {elapsed:.3f}s")
print(f"Keys in results: {list(results.keys())}")
print(f"j1: {results.get('j1', {}).get('outputs', 'NOT PRESENT')}")
print(f"o1: {results.get('o1', {}).get('outputs', 'NOT PRESENT')}")

# Test 2: Wait and check again
time.sleep(3)
print(f"\nAfter 3s wait:")
print(f"j1: {results.get('j1', {}).get('outputs', 'NOT PRESENT')}")
print(f"o1: {results.get('o1', {}).get('outputs', 'NOT PRESENT')}")
