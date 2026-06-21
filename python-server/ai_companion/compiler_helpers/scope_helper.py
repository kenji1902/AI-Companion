"""
Scope node helper — executes a scope's user code with {{Node_Blocks}} already
replaced by the inner subgraph's emitted Python code.

The scope's code runs via exec() with the following available in scope:
- All resolved input variables (from upstream connections)
- results, _callbacks, skip_map, cache (so inner subgraph code can use them)
- The scope's output variables (initialized to None, collected after exec)
"""

import sys as _sys
import io as _io
import traceback as _traceback


def _scope_exec(code, inputs, output_names, results, _callbacks, skip_map, cache):
    """
    Execute scope code with {{Node_Blocks}} already replaced.

    The code is exec'd with inputs injected as local variables.
    Output variables are collected from the local frame after execution.

    Args:
        code: The full Python code string ({{Node_Blocks}} already substituted)
        inputs: dict of input variable name -> value (from upstream connections)
        output_names: list of output variable names to collect
        results: The shared results dict (inner nodes read/write here)
        _callbacks: Callback dict (inner nodes use for on_node_start/on_node_result)
        skip_map: Skip map dict (inner nodes use for skip checks)
        cache: Cache dict (inner nodes use for caching)

    Returns:
        (outputs: dict, error: str or None)
        outputs maps "out-{name}" -> value for each output variable.
    """
    _error = None
    _outputs = {}

    # Include caller's module globals so inner node code can access
    # module-level helpers like _transform_exec, _skip_downstream, etc.
    _caller_globals = _sys._getframe(1).f_globals
    _exec_globals = dict(_caller_globals)
    _exec_globals.update({
        "results": results,
        "_callbacks": _callbacks,
        "skip_map": skip_map,
        "cache": cache,
        "_scope_inputs": inputs,
    })

    # Inject input variables into globals so the user's code can use them directly
    _exec_globals.update(inputs)

    # Also create a locals dict with inputs + output vars initialized to None
    _exec_locals = dict(inputs)
    for name in output_names:
        _exec_locals[name] = None

    try:
        exec(code, _exec_globals, _exec_locals)
    except Exception as e:
        _error = f"{type(e).__name__}: {e}\n{_traceback.format_exc()}"

    # Collect output variables from local frame
    for name in output_names:
        value = _exec_locals.get(name)
        # If not set in local frame, scan results dict for matching key
        # (inner nodes store outputs in results[node_id]["outputs"])
        if value is None:
            for _r_id, _r_entry in results.items():
                if isinstance(_r_entry, dict):
                    _r_outputs = _r_entry.get("outputs", {})
                    # Check direct: results[node]["outputs"]["out-<name>"]
                    if f"out-{name}" in _r_outputs:
                        value = _r_outputs[f"out-{name}"]
                        break
                    # Check nested: results[node]["outputs"]["result"][name]
                    if "result" in _r_outputs and isinstance(_r_outputs["result"], dict):
                        if name in _r_outputs["result"]:
                            value = _r_outputs["result"][name]
                            break
        _outputs[f"out-{name}"] = value

    return _outputs, _error
