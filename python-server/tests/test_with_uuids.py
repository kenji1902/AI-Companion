"""
Test with UUID-like node IDs to reproduce the UI error.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler
import time

# Use UUID-like IDs matching the real UI format
flow = {
  "nodes": [
    { "id": "transformNode-1234567890123", "type": "transformNode", "data": {"label": "transform1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": 'result = "hello"'} },
    { "id": "splitterNode-2345678901234", "type": "splitterNode", "data": {"label": "splitter"}, "config": {"inputs": {"var1": {"type": "string"}}, "outputs": {"out1": {"type": "string"}, "out2": {"type": "string"}}} },
    { "id": "transformNode-3456789012345", "type": "transformNode", "data": {"label": "transform2"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "transformNode-4567890123456", "type": "transformNode", "data": {"label": "transform3"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "joinNode-5678901234567", "type": "joinNode", "data": {"label": "join"}, "config": {"inputs": {"var1": {"type": "string"}, "var2": {"type": "string"}}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1 + var2"} },
    { "id": "outputNode-6789012345678", "type": "outputNode", "data": {"label": "output"}, "config": {"outputs": {}} }
  ],
  "edges": [
    {"source": "splitterNode-2345678901234", "sourceHandle": "out-out1", "target": "transformNode-3456789012345", "targetHandle": "var-var1"},
    {"source": "splitterNode-2345678901234", "sourceHandle": "out-out2", "target": "transformNode-4567890123456", "targetHandle": "var-var1"},
    {"source": "transformNode-3456789012345", "sourceHandle": "out-out1", "target": "joinNode-5678901234567", "targetHandle": "var-var1"},
    {"source": "transformNode-4567890123456", "sourceHandle": "out-out1", "target": "joinNode-5678901234567", "targetHandle": "var-var2"},
    {"source": "transformNode-1234567890123", "sourceHandle": "out-out1", "target": "splitterNode-2345678901234", "targetHandle": "var-var1"},
    {"source": "joinNode-5678901234567", "sourceHandle": "out-out1", "target": "outputNode-6789012345678", "targetHandle": "input"}
  ]
}

compiler = PipelineCompiler()
script = compiler.compile("outputNode-6789012345678", flow["nodes"], flow["edges"])

print("=== Testing with callbacks ===")
events = []

def on_node_start(nid):
    events.append(f"start:{nid}")

def on_node_result(result):
    node_id = result['node_id']
    outputs = result.get('outputs', {})
    error = result.get('error')
    status = f"error={error}" if error else f"outputs={outputs}"
    events.append(f"result:{node_id}:{status}")

t0 = time.time()
ns = {}
exec(script, ns)
results = ns["compiled_flow"](
    results=None,
    _callbacks={
        "on_node_start": on_node_start,
        "on_node_result": on_node_result,
        "on_node_stdout": lambda nid, line: None,
    }
)
elapsed = time.time() - t0

print(f"Elapsed: {elapsed:.3f}s")
print()
print("=== Events ===")
for e in events:
    print(f"  {e}")
print()

print("=== Results ===")
for nid, result in sorted(results.items()):
    err = result.get('error')
    outs = result.get('outputs', {})
    if err:
        print(f"  {nid}: ERROR={err}")
    else:
        print(f"  {nid}: outputs={outs}")
