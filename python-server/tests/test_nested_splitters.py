"""
Test nested splitters scenario:
  splitter-A → transform-2 → output-2 (fire-and-forget)
             → splitter-A2 → transform-A2-1 → join-1
                           → transform-A2-2 → join-1 → output-1
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler
import time

flow = {
  "nodes": [
    { "id": "input-1", "type": "inputNode", "data": {"label": "input"}, "config": {"outputs": {"x": {"type": "string"}}} },
    { "id": "splitter-A", "type": "splitterNode", "data": {"label": "splitterA"}, "config": {"inputs": {"v": {"type": "string"}}, "outputs": {"o1": {"type": "string"}, "o2": {"type": "string"}}} },
    { "id": "transform-2", "type": "transformNode", "data": {"label": "t2"}, "config": {"inputs": {}, "outputs": {"o1": {"type": "string"}}, "code": "result = v + '_branch1'"} },
    { "id": "splitter-A2", "type": "splitterNode", "data": {"label": "splitterA2"}, "config": {"inputs": {"v": {"type": "string"}}, "outputs": {"o1": {"type": "string"}, "o2": {"type": "string"}}} },
    { "id": "transform-A2-1", "type": "transformNode", "data": {"label": "tA2-1"}, "config": {"inputs": {}, "outputs": {"o1": {"type": "string"}}, "code": "result = v + '_sub1'"} },
    { "id": "transform-A2-2", "type": "transformNode", "data": {"label": "tA2-2"}, "config": {"inputs": {}, "outputs": {"o1": {"type": "string"}}, "code": "result = v + '_sub2'"} },
    { "id": "join-1", "type": "joinNode", "data": {"label": "join1"}, "config": {"inputs": {"v1": {"type": "string"}, "v2": {"type": "string"}}, "outputs": {"o1": {"type": "string"}}, "code": "result = v1 + ' + ' + v2"} },
    { "id": "output-1", "type": "outputNode", "data": {"label": "output"}, "config": {"outputs": {}} },
    { "id": "output-2", "type": "outputNode", "data": {"label": "output2"}, "config": {"outputs": {}} }
  ],
  "edges": [
    {"source": "input-1", "sourceHandle": "out-x", "target": "splitter-A", "targetHandle": "var-v"},
    {"source": "splitter-A", "sourceHandle": "out-o1", "target": "transform-2", "targetHandle": "var-v"},
    {"source": "transform-2", "sourceHandle": "out-o1", "target": "output-2", "targetHandle": "input"},
    {"source": "splitter-A", "sourceHandle": "out-o2", "target": "splitter-A2", "targetHandle": "var-v"},
    {"source": "splitter-A2", "sourceHandle": "out-o1", "target": "transform-A2-1", "targetHandle": "var-v"},
    {"source": "splitter-A2", "sourceHandle": "out-o2", "target": "transform-A2-2", "targetHandle": "var-v"},
    {"source": "transform-A2-1", "sourceHandle": "out-o1", "target": "join-1", "targetHandle": "var-v1"},
    {"source": "transform-A2-2", "sourceHandle": "out-o1", "target": "join-1", "targetHandle": "var-v2"},
    {"source": "join-1", "sourceHandle": "out-o1", "target": "output-1", "targetHandle": "input"}
  ]
}

compiler = PipelineCompiler()
try:
    script = compiler.compile("output-1", flow["nodes"], flow["edges"])
    print("=== Compiled successfully! ===")
    
    # Save for inspection
    with open("tests/gen_nested.py", "w") as f:
        f.write(script)
    
    # Run it
    results = {}
    ns = {}
    exec(script, ns)
    results = ns["compiled_flow"](
        results={"input-1": {"node_id": "input-1", "node_type": "inputNode", "node_label": "input", "outputs": {"out-x": "hello"}, "execution_log": {}, "error": None}},
        _callbacks={
            "on_node_start": lambda nid: print(f"START {nid}"),
            "on_node_result": lambda r: print(f"RESULT {r['node_id']}: outputs={r.get('outputs', {})}, error={r.get('error')}"),
            "on_node_stdout": lambda nid, line: None,
        }
    )
    print("\n=== Final Results ===")
    for nid, result in sorted(results.items()):
        err = result.get('error')
        outs = result.get('outputs', {})
        if err:
            print(f"  {nid}: ERROR: {err}")
        else:
            print(f"  {nid}: OK - outputs={outs}")
except Exception as e:
    import traceback
    traceback.print_exc()
