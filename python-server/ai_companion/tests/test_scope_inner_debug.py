"""
Debug test: trace exactly what happens when scope executes inner transform.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from ai_companion.compiler_helpers.scope_helper import _scope_exec
from ai_companion.compiler_helpers.transform_helper import _transform_exec

# Step 1: Test transform with no output defs
print("=== Step 1: _transform_exec with no output defs ===")
outputs, stdout, err = _transform_exec("scope_result = 42", {}, None, None)
print(f"  outputs = {outputs}")
print(f"  stdout = {stdout}")
print(f"  err = {err}")

# Step 2: Simulate what the compiled inner code does
print("\n=== Step 2: Simulate compiled scope code ===")
results = {}
inner_code = """
_outputs, _stdout_text, _error = _transform_exec("scope_result = 42", {}, None, None)
results["transformNode-inner-1"] = {"outputs": _outputs}
print("DEBUG inner _outputs =", _outputs)
"""
scope_outputs, scope_err = _scope_exec(
    code=inner_code,
    inputs={},
    output_names=["scope_result"],
    results=results,
    _callbacks={},
    skip_map={},
    cache={},
)
print(f"  scope_outputs = {scope_outputs}")
print(f"  scope_err = {scope_err}")
print(f"  results after = {dict(results)}")
