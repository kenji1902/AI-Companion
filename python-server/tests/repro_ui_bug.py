"""
Reproduce the UI bug where transform3 shows error = join node ID.
Let me generate the script with real mock flow data and look for the bug.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler

# Use IDs similar to what the user has
flow = {
  "nodes": [
    { "id": "transformNode-1780584610512", "type": "transformNode", "data": {"label": "transform1"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": 'result = "hello"'} },
    { "id": "splitterNode-1780584610513", "type": "splitterNode", "data": {"label": "splitter"}, "config": {"inputs": {"var1": {"type": "string"}}, "outputs": {"out1": {"type": "string"}, "out2": {"type": "string"}}} },
    { "id": "transformNode-1780584610514", "type": "transformNode", "data": {"label": "transform2"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "transformNode-1780584610515", "type": "transformNode", "data": {"label": "transform3"}, "config": {"inputs": {}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1"} },
    { "id": "joinNode-1780678299323", "type": "joinNode", "data": {"label": "join"}, "config": {"inputs": {"var1": {"type": "string"}, "var2": {"type": "string"}}, "outputs": {"out1": {"type": "string"}}, "code": "result = var1 + var2"} },
    { "id": "outputNode-1780584610517", "type": "outputNode", "data": {"label": "output"}, "config": {"outputs": {}} }
  ],
  "edges": [
    {"source": "splitterNode-1780584610513", "sourceHandle": "out-out1", "target": "transformNode-1780584610514", "targetHandle": "var-var1"},
    {"source": "splitterNode-1780584610513", "sourceHandle": "out-out2", "target": "transformNode-1780584610515", "targetHandle": "var-var1"},
    {"source": "transformNode-1780584610514", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var1"},
    {"source": "transformNode-1780584610515", "sourceHandle": "out-out1", "target": "joinNode-1780678299323", "targetHandle": "var-var2"},
    {"source": "transformNode-1780584610512", "sourceHandle": "out-out1", "target": "splitterNode-1780584610513", "targetHandle": "var-var1"},
    {"source": "joinNode-1780678299323", "sourceHandle": "out-out1", "target": "outputNode-1780584610517", "targetHandle": "input"}
  ]
}

compiler = PipelineCompiler()
script = compiler.compile("outputNode-1780584610517", flow["nodes"], flow["edges"])

# Save the script for inspection
with open("tests/repro_script.py", "w") as f:
    f.write(script)

print("Script saved. Now running...")

# Now run with exec to test
ns = {}
exec(script, ns)
results = ns["compiled_flow"](
    results=None,
    _callbacks={
        "on_node_start": lambda nid: print(f"START {nid}"),
        "on_node_result": lambda r: print(f"RESULT {r['node_id']}: error={r.get('error')}, outputs={r.get('outputs', {})}"),
        "on_node_stdout": lambda nid, line: print(f"STDOUT {nid}: {line}"),
    }
)
print("\n=== Final Results ===")
for nid, result in sorted(results.items()):
    err = result.get('error')
    if err:
        print(f"  {nid}: ERROR: {err}")
    else:
        print(f"  {nid}: OK - outputs={result.get('outputs', {})}")
