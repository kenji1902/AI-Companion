"""
Test the PipelineCompiler end-to-end with various flow structures.
"""
import sys
sys.path.insert(0, ".")
from ai_companion.compiler import PipelineCompiler


def test_simple_flow():
    """Test input -> transform -> output"""
    print("\nTest 1: Simple Flow (input -> transform -> output)")
    c = PipelineCompiler()

    nodes = [
        {"id": "n1", "type": "inputNode", "data": {"label": "Input"}, "config": {"description": "hello"}},
        {"id": "n2", "type": "transformNode", "data": {"label": "Transform"}, "config": {
            "code": "result = input_text.upper()",
            "inputs": {"input_text": {"default": ""}},
            "outputs": {"result": {"type": "string"}},
        }},
        {"id": "n3", "type": "outputNode", "data": {"label": "Output"}, "config": {}},
    ]
    edges = [
        {"source": "n1", "target": "n2", "sourceHandle": "output", "targetHandle": "var-input_text"},
        {"source": "n2", "target": "n3", "sourceHandle": "out-result", "targetHandle": ""},
    ]

    try:
        script = c.compile("n3", nodes, edges)
        ns = {}
        exec(script, ns)
        results = ns["compiled_flow"]()
        output = results.get("n2", {}).get("outputs", {})
        assert output.get("out-result") == "HELLO", f"Expected HELLO, got {output}"
        print("  PASS: Simple flow works correctly")
        return True
    except Exception as e:
        print(f"  FAIL: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_splitter_join_flow():
    """Test input -> transform -> splitter -> [branch1, branch2] -> join -> output"""
    print("\nTest 2: Splitter + Join Flow")
    c = PipelineCompiler()

    nodes = [
        {"id": "n1", "type": "inputNode", "data": {"label": "Input"}, "config": {"description": "5"}},
        {"id": "n2", "type": "splitterNode", "data": {"label": "Splitter"}, "config": {
            "inputs": {"value": {"default": ""}},
            "outputs": {"a": {"type": "string"}, "b": {"type": "string"}},
        }},
        {"id": "n3", "type": "transformNode", "data": {"label": "Branch1"}, "config": {
            "code": "result = int(value) * 2",
            "inputs": {"value": {"default": ""}},
            "outputs": {"result": {"type": "string"}},
        }},
        {"id": "n4", "type": "transformNode", "data": {"label": "Branch2"}, "config": {
            "code": "result = int(value) * 10",
            "inputs": {"value": {"default": ""}},
            "outputs": {"result": {"type": "string"}},
        }},
        {"id": "n5", "type": "joinNode", "data": {"label": "Join"}, "config": {
            "code": "result = f\"x={branch_n3}, y={branch_n4}\"",
            "inputs": {"branch_n3": {"default": ""}, "branch_n4": {"default": ""}},
            "outputs": {"result": {"type": "string"}},
        }},
        {"id": "n6", "type": "outputNode", "data": {"label": "Output"}, "config": {}},
    ]
    edges = [
        {"source": "n1", "target": "n2", "sourceHandle": "output", "targetHandle": "var-value"},
        {"source": "n2", "target": "n3", "sourceHandle": "out-a", "targetHandle": "var-value"},
        {"source": "n2", "target": "n4", "sourceHandle": "out-b", "targetHandle": "var-value"},
        {"source": "n3", "target": "n5", "sourceHandle": "out-result", "targetHandle": "var-branch_n3"},
        {"source": "n4", "target": "n5", "sourceHandle": "out-result", "targetHandle": "var-branch_n4"},
        {"source": "n5", "target": "n6", "sourceHandle": "out-result", "targetHandle": ""},
    ]

    try:
        script = c.compile("n6", nodes, edges)
        print(f"  Script length: {len(script)} chars")
        ns = {}
        exec(script, ns)
        results = ns["compiled_flow"]()
        output = results.get("n5", {}).get("outputs", {})
        out_val = output.get("result")
        print(f"  Output: {out_val!r}")
        assert out_val == "x=10, y=50", f"Expected 'x=10, y=50', got {out_val!r}"
        print("  PASS: Splitter+Join flow works correctly")
        return True
    except Exception as e:
        print(f"  FAIL: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    all_pass = True
    all_pass &= test_simple_flow()
    all_pass &= test_splitter_join_flow()
    print()
    if all_pass:
        print("All tests passed!")
    else:
        print("Some tests FAILED!")
        sys.exit(1)

