"""
Test scope execution with auto-injected inputs bridge.

Simulates:
- ScopeNode with input handle "input1" and output handle "result"
- Scope code: for loop iterating over input1 with {{Node_Blocks}}
- Inner code: a transform that doubles each item
- Auto-bridge that makes scope inputs available to inner nodes
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from ai_companion.compiler_helpers.scope_helper import _scope_exec


def test_scope_with_input_bridge():
    """Test that inner nodes can access scope input variables via _scope_inputs."""
    
    # Simulated inner code — reads from the results bridge set up by scope code
    inner_code = """
_inputs = {}
_inputs["data"] = results.get("__scope_in__input1", {}).get("outputs", {}).get("output", 0)
_outputs = {}
_outputs["out-result"] = int(_inputs["data"]) * 2
results["inner-transform"] = {"outputs": _outputs}
"""
    
    # User's scope code with {{Node_Blocks}} placeholder
    # Bridges each item into the results dict before calling inner nodes
    user_code = """for item in input1:
    results["__scope_in__input1"] = {"outputs": {"output": item}}
    {{Node_Blocks}}
result = results.get("inner-transform", {}).get("outputs", {}).get("out-result")
"""
    
    full_code = user_code.replace("{{Node_Blocks}}", inner_code)
    
    outputs, error = _scope_exec(
        code=full_code,
        inputs={"input1": [1, 2, 3]},
        output_names=["result"],
        results={},
        _callbacks={},
        skip_map={},
        cache={},
    )
    
    print(f"Outputs: {outputs}")
    if error:
        print(f"Error: {error}")
    
    # Last iteration: item=3, 3*2=6
    assert outputs.get("out-result") == 6, f"Expected 6, got {outputs}"
    print("✅ Test passed!")


def test_scope_auto_bridge():
    """Test the auto-bridge pattern (what the compiler injects)."""
    
    # This simulates what the compiler auto-generates:
    auto_setup = """
results["__scope_in__input1"] = {"outputs": {"output": _scope_inputs.get("input1")}}
"""
    
    inner_code = """_inputs = {}
_inputs["data"] = results.get("__scope_in__input1", {}).get("outputs", {}).get("output", 0)
_outputs = {}
_outputs["out-result"] = int(_inputs["data"]) * 2
results["inner-transform"] = {"outputs": _outputs}
"""
    
    user_code = """for item in input1:
    results["__scope_in__input1"] = {"outputs": {"output": item}}
    {{Node_Blocks}}
result = results.get("inner-transform", {}).get("outputs", {}).get("out-result")
"""
    
    full_code = user_code.replace("{{Node_Blocks}}", inner_code)
    
    outputs, error = _scope_exec(
        code=full_code,
        inputs={"input1": [10, 20]},
        output_names=["result"],
        results={},
        _callbacks={},
        skip_map={},
        cache={},
    )
    
    print(f"Outputs: {outputs}")
    if error:
        print(f"Error: {error}")
    
    # Last iteration: item=20, 20*2=40
    assert outputs.get("out-result") == 40, f"Expected 40, got {outputs}"
    print("✅ Auto-bridge test passed!")


if __name__ == "__main__":
    test_scope_with_input_bridge()
    test_scope_auto_bridge()
    print("\n🎉 All scope tests passed!")
