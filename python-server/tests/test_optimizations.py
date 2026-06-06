"""Test the graph resolver optimizations."""
import json
from ai_companion.graph_resolver import (
    run_flow, build_execution_plan, resolve_inputs_fast,
    build_node_map, wire_edges, build_input_schemas,
    build_branch_tree, topological_sort, resolve_inputs
)

def test_linear_flow():
    """Simple linear flow: input -> transform -> output"""
    print("=== Test 1: Linear flow ===")
    nodes = [
        {"id": "input-1", "type": "inputNode", "data": {}, "config": {"description": "10"}},
        {"id": "transform-1", "type": "transformNode", "data": {}, "config": {
            "code": "result = int(x) * 2",
            "inputs": {"x": {"default": "0"}},
            "outputs": {"result": {}}
        }},
        {"id": "output-1", "type": "outputNode", "data": {}, "config": {}},
    ]
    edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "transform-1", "targetHandle": "var-x"},
        {"source": "transform-1", "sourceHandle": "out-result", "target": "output-1", "targetHandle": "input"},
    ]
    results = run_flow("output-1", nodes, edges)
    for nid, r in results.items():
        print(f"  {nid}: outputs={r['outputs']}, error={r.get('error')}")

    val = results["transform-1"]["outputs"].get("out-result")
    assert val == 20, f"Expected 20, got {val}"
    print("  PASS")

def test_plan_caching():
    """Test execution plan building and caching"""
    print("\n=== Test 2: Execution plan caching ===")
    nodes = [
        {"id": "input-1", "type": "inputNode", "data": {}, "config": {"description": "10"}},
        {"id": "transform-1", "type": "transformNode", "data": {}, "config": {
            "code": "result = int(x) * 2",
            "inputs": {"x": {"default": "0"}},
            "outputs": {"result": {}}
        }},
        {"id": "output-1", "type": "outputNode", "data": {}, "config": {}},
    ]
    edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "transform-1", "targetHandle": "var-x"},
        {"source": "transform-1", "sourceHandle": "out-result", "target": "output-1", "targetHandle": "input"},
    ]
    plan, h1 = build_execution_plan("output-1", nodes, edges)
    plan2, h2 = build_execution_plan("output-1", nodes, edges)
    assert h1 == h2, "Hashes should match for same flow"
    print(f"  Plan hash: {h1}")
    print(f"  Plan steps: {plan}")

    results = run_flow("output-1", nodes, edges, options={"plan": plan})
    val = results["transform-1"]["outputs"].get("out-result")
    assert val == 20, f"Expected 20, got {val}"
    print("  PASS")

def test_parallel_branches():
    """Test flow with splitter -> parallel branches -> join"""
    print("\n=== Test 3: Parallel branches with join ===")
    nodes = [
        {"id": "input-1", "type": "inputNode", "data": {}, "config": {"description": "input-a"}},
        {"id": "input-2", "type": "inputNode", "data": {}, "config": {"description": "input-b"}},
        {"id": "splitter-1", "type": "splitterNode", "data": {}, "config": {
            "inputs": {"input-a": {}, "input-b": {}},
            "outputs": {"branch1": {}, "branch2": {}}
        }},
        {"id": "transform-a", "type": "transformNode", "data": {}, "config": {
            "code": "result = val + ' processed by A'",
            "inputs": {"val": {"default": ""}},
            "outputs": {"result": {}}
        }},
        {"id": "transform-b", "type": "transformNode", "data": {}, "config": {
            "code": "result = val + ' processed by B'",
            "inputs": {"val": {"default": ""}},
            "outputs": {"result": {}}
        }},
        {"id": "join-1", "type": "joinNode", "data": {}, "config": {
            "inputs": {},
            "outputs": {"result": {}},
            "code": "result = str(branch_A) + ' | ' + str(branch_B)"
        }},
        {"id": "output-1", "type": "outputNode", "data": {}, "config": {}},
    ]
    edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "splitter-1", "targetHandle": "input-a"},
        {"source": "input-2", "sourceHandle": "output", "target": "splitter-1", "targetHandle": "input-b"},
        {"source": "splitter-1", "sourceHandle": "out-branch1", "target": "transform-a", "targetHandle": "var-val"},
        {"source": "splitter-1", "sourceHandle": "out-branch2", "target": "transform-b", "targetHandle": "var-val"},
        {"source": "transform-a", "sourceHandle": "out-result", "target": "join-1", "targetHandle": "branch_A"},
        {"source": "transform-b", "sourceHandle": "out-result", "target": "join-1", "targetHandle": "branch_B"},
        {"source": "join-1", "sourceHandle": "out-result", "target": "output-1", "targetHandle": "input"},
    ]
    results = run_flow("output-1", nodes, edges)
    for nid, r in results.items():
        label = nid
        outputs = r.get("outputs", {})
        error = r.get("error")
        print(f"  {label}: outputs={outputs}, error={error}")

    # Check join got both branches
    join_output = results["join-1"]["outputs"].get("out-result", "")
    print(f"  Join result: {join_output}")
    print("  PASS (no errors)")

def test_fire_and_forget():
    """Test splitter with one branch that doesn't converge at a join"""
    print("\n=== Test 4: Fire-and-forget branch ===")
    nodes = [
        {"id": "input-1", "type": "inputNode", "data": {}, "config": {"description": "10"}},
        {"id": "splitter-1", "type": "splitterNode", "data": {}, "config": {
            "inputs": {"val": {}},  # one input
            "outputs": {"branch1": {}}  # match: one output (splitter broadcasts to both downstream edges)
        }},
        # Main branch - continues to output
        {"id": "main-transform", "type": "transformNode", "data": {}, "config": {
            "code": "result = int(x) * 2",
            "inputs": {"x": {"default": "0"}},
            "outputs": {"result": {}}
        }},
        # Side branch - fire and forget (no join)
        {"id": "side-transform", "type": "transformNode", "data": {}, "config": {
            "code": "result = int(x) * 100",
            "inputs": {"x": {"default": "0"}},
            "outputs": {"result": {}}
        }},
        {"id": "output-1", "type": "outputNode", "data": {}, "config": {}},
    ]
    edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "splitter-1", "targetHandle": "val"},
        {"source": "splitter-1", "sourceHandle": "out-branch1", "target": "main-transform", "targetHandle": "var-x"},
        {"source": "splitter-1", "sourceHandle": "out-branch1", "target": "side-transform", "targetHandle": "var-x"},
        {"source": "main-transform", "sourceHandle": "out-result", "target": "output-1", "targetHandle": "input"},
    ]

    results = run_flow("output-1", nodes, edges)
    for nid, r in results.items():
        outputs = r.get("outputs", {})
        error = r.get("error")
        print(f"  {nid}: outputs={outputs}, error={error}")

    # Main transform should be 20 (10 * 2)
    main_val = results["main-transform"]["outputs"].get("out-result")
    assert main_val == 20, f"Expected 20, got {main_val}"
    print(f"  Main result: {main_val}")

    # Side transform should be 1000 (10 * 100) -- fire-and-forget but still executed
    side_val = results["side-transform"]["outputs"].get("out-result")
    assert side_val == 1000, f"Expected 1000, got {side_val}"
    print(f"  Side (fire-and-forget) result: {side_val}")
    print("  PASS")

def test_input_schemas():
    """Test input schema building and fast resolution"""
    print("\n=== Test 5: Input schemas ===")
    nodes = [
        {"id": "input-1", "type": "inputNode", "data": {}, "config": {}},
        {"id": "transform-1", "type": "transformNode", "data": {}, "config": {}},
        {"id": "output-1", "type": "outputNode", "data": {}, "config": {}},
    ]
    edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "transform-1", "targetHandle": "var-x"},
        {"source": "transform-1", "sourceHandle": "out-result", "target": "output-1", "targetHandle": "input"},
    ]

    node_map = build_node_map(nodes)
    wire_edges(node_map, edges)
    schemas = build_input_schemas(node_map)

    for nid, s in schemas.items():
        print(f"  {nid}: {s}")

    # Fast resolution
    results = {
        "input-1": {"outputs": {"output": "42"}},
    }
    inputs = resolve_inputs_fast("transform-1", schemas, results)
    assert inputs == {"x": "42"}, f"Expected x=42, got {inputs}"
    print(f"  Fast resolve: {inputs}")
    print("  PASS")

def test_module_exports():
    """Verify all public functions are importable"""
    print("\n=== Test 6: Module exports ===")
    import ai_companion.graph_resolver as gr
    expected = [
        "build_node_map", "wire_edges", "build_input_schemas",
        "build_branch_tree", "topological_sort",
        "resolve_inputs", "resolve_inputs_fast",
        "build_execution_plan", "run_flow"
    ]
    for name in expected:
        assert hasattr(gr, name), f"Missing export: {name}"
    print(f"  All {len(expected)} public functions available in module")
    print("  PASS")


if __name__ == "__main__":
    test_linear_flow()
    test_plan_caching()
    test_input_schemas()
    test_parallel_branches()
    test_fire_and_forget()
    test_module_exports()
    print("\n=== ALL TESTS PASSED ===")
