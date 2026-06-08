"""
Test the compile endpoint directly.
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

compiler = PipelineCompiler()
script = compiler.compile("output-1", flow["nodes"], flow["edges"])

# Test: exec through the compiled_flow function via routes.py's mechanism
# The routes.py uses callbacks to stream events
import time

def test_callback():
    events = []
    
    def on_node_start(nid):
        events.append(f"start:{nid}")
    
    def on_node_result(result):
        events.append(f"result:{result['node_id']}:{result.get('outputs',{}).get('out-out1', '')}")
    
    def on_node_stdout(nid, line):
        events.append(f"stdout:{nid}:{line}")
    
    print("=== Running with callbacks ===")
    t0 = time.time()
    ns = {}
    exec(script, ns)
    results = ns["compiled_flow"](
        results=None,
        _callbacks={
            "on_node_start": on_node_start,
            "on_node_result": on_node_result,
            "on_node_stdout": on_node_stdout,
        }
    )
    elapsed = time.time() - t0
    
    print(f"Elapsed: {elapsed:.3f}s")
    print()
    print("=== Events ===")
    for e in events:
        print(f"  {e}")
    print()
    print("=== Final results ===")
    for nid, result in sorted(results.items()):
        print(f"  {nid}: outputs={result.get('outputs', {})}, error={result.get('error')}")

test_callback()
