"""
Test that the PipelineCompiler can compile a flow containing a ScopeNode.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from ai_companion.compiler import PipelineCompiler


def test_compile_scope_no_inner():
    """Compile a simple flow with a scope node but no inner flow document yet."""
    compiler = PipelineCompiler()
    
    nodes = [
        {
            "id": "input-1",
            "type": "inputNode",
            "data": {"label": "Input", "description": "hello"},
            "config": {},
        },
        {
            "id": "scope-1",
            "type": "scopeNode",
            "data": {"label": "Scope", "description": "my scope"},
            "config": {
                "inputs": {"input1": {"type": "any", "default": ""}},
                "outputs": {"result": {"type": "any"}},
                "code": "result = input1\n{{Node_Blocks}}",
                "scopeFlowId": "scope-flow-main-scope-nonexistent",
            },
        },
        {
            "id": "output-1",
            "type": "outputNode",
            "data": {"label": "Output"},
            "config": {},
        },
    ]
    
    edges = [
        {"source": "input-1", "target": "scope-1", "sourceHandle": "output", "targetHandle": "var-input1"},
        {"source": "scope-1", "target": "output-1", "sourceHandle": "out-result", "targetHandle": "input"},
    ]
    
    try:
        script = compiler.compile("output-1", nodes, edges, {"run_all": True})
        print(f"✅ Compiled successfully ({len(script)} chars)")
        print("--- Script preview ---")
        # Print first 30 lines
        lines = script.split("\n")
        for i, line in enumerate(lines[:30]):
            print(f"  {i+1:3d}: {line}")
        print("  ...")
        return script
    except Exception as e:
        import traceback
        print(f"❌ Compilation failed: {e}")
        traceback.print_exc()
        return None


if __name__ == "__main__":
    script = test_compile_scope_no_inner()
    if script:
        # Try executing it
        try:
            ns = {}
            exec(script, ns)
            results = ns["compiled_flow"]()
            print("\n✅ Execution results:")
            for k, v in results.items():
                print(f"  {k}: {v}")
        except Exception as e:
            import traceback
            print(f"\n❌ Execution failed: {e}")
            traceback.print_exc()
