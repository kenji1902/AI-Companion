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


class _DynamicInputLocals(dict):
    """Locals dict that dynamically resolves certain keys from results.

    Used when a scope node's upstream source is async (e.g. a collector node).
    The scope's input variable (e.g. `input1`) will re-read from the source
    node's latest output on every access, instead of using a frozen value.

    exec() calls __getitem__ on the LOCALS dict for LOAD_NAME lookups,
    so we override __getitem__ here (NOT on the globals dict).

    Args:
        base: Base locals dict
        results: The shared results dict
        upstream_map: dict of input_name -> (source_node_id, output_handle)
    """
    def __init__(self, base, results, upstream_map):
        super().__init__(base)
        self._results = results
        self._upstream_map = upstream_map

    def __getitem__(self, key):
        if key in self._upstream_map:
            src_id, src_key = self._upstream_map[key]
            # Always return from results (even if None) instead of falling
            # through to super().__getitem__ which raises KeyError -> NameError
            return self._results.get(src_id, {}).get("outputs", {}).get(src_key)
        return super().__getitem__(key)

# Persistent scope state — keyed by node_id.
# Survives across collector ticks so scope code can accumulate state
# without relying on the results dict.
_scope_persist = {}


def _scope_get_state(node_id):
    """Get or create a persistent state dict for the given scope node."""
    if node_id is None:
        return {}
    if node_id not in _scope_persist:
        _scope_persist[node_id] = {}
    return _scope_persist[node_id]


def _scope_clear_persist():
    """Clear all cached scope state. Call when the flow stops."""
    _scope_persist.clear()


def _scope_exec(code, inputs, output_names, results, _callbacks, skip_map, cache, node_id=None, persistent_locals=False, dynamic_inputs=None):
    """
    Execute scope code with {{Node_Blocks}} already replaced.

    The code is exec'd with inputs injected as local variables.
    Output variables are collected from the local frame after execution.
    Stdout is captured and streamed in real-time via _callbacks['on_node_stdout'].

    Shares scope variables with inner transform nodes by wrapping
    _transform_exec to inject scope locals as inputs and copy back
    any modified values.

    Args:
        code: The full Python code string ({{Node_Blocks}} already substituted)
        inputs: dict of input variable name -> value (from upstream connections)
        output_names: list of output variable names to collect
        results: The shared results dict (inner nodes read/write here)
        _callbacks: Callback dict (inner nodes use for on_node_start/on_node_result)
        skip_map: Skip map dict (inner nodes use for skip checks)
        cache: Cache dict (inner nodes use for caching)
        node_id: optional node ID for routing stdout to the right node
        persistent_locals: When True, _scope_state persists across invocations
        dynamic_inputs: optional dict of input_name -> (source_node_id, output_handle).
                        When provided, those inputs re-read from results on each
                        access instead of using frozen values. Used when upstream
                        is a collector node (async source).

    Returns:
        (outputs: dict, stdout_text: str, error: str or None)
        outputs maps "out-{name}" -> value for each output variable.
    """
    _capture = _io.StringIO()
    _error = None
    _outputs = {}

    # Build stdout callback from _callbacks if available
    _scope_stdout_cb = None
    if _callbacks and _callbacks.get("on_node_stdout") and node_id:
        _outer_stdout = _callbacks["on_node_stdout"]
        _scope_stdout_cb = lambda line: _outer_stdout(node_id, line)

    # Create a custom print function that writes to local StringIO
    def _capture_print(*args, sep=' ', end='\n', file=None, flush=False):
        text = sep.join(str(a) for a in args) + end
        _capture.write(text)
        if _scope_stdout_cb and text:
            _scope_stdout_cb(text)

    # Determine which inputs should be dynamic (re-read from results on each access)
    _dynamic_names = set(dynamic_inputs.keys()) if dynamic_inputs else set()

    # Include caller's module globals so inner node code can access
    # module-level helpers like _transform_exec, _skip_downstream, etc.
    _caller_globals = _sys._getframe(1).f_globals

    if _dynamic_names:
        # Use _DynamicInputLocals so certain inputs re-read from results dynamically.
        # exec() calls __getitem__ on the LOCALS dict for LOAD_NAME, so we put the
        # dynamic resolution layer on locals, not globals.
        _exec_globals = dict(_caller_globals)
        _exec_globals.update({
            "results": results,
            "_callbacks": _callbacks,
            "skip_map": skip_map,
            "cache": cache,
            "_scope_inputs": inputs,
            "_scope_state": _scope_get_state(node_id),
            "print": _capture_print,
        })
        # Put all input names in globals (static values used as fallback)
        _exec_globals.update(inputs)

        # Build locals dict with dynamic resolution for certain input names.
        # Put static inputs + output vars in the base locals dict.
        # Also inject _scope_state into locals so it's always findable by
        # exec() regardless of name resolution order quirks.
        _static_locals = {}
        for _k, _v in inputs.items():
            if _k not in _dynamic_names:
                _static_locals[_k] = _v
        for name in output_names:
            _static_locals[name] = None
        _static_locals["_scope_state"] = _scope_get_state(node_id)
        _exec_locals = _DynamicInputLocals(_static_locals, results, dynamic_inputs)
    else:
        _exec_globals = dict(_caller_globals)
        _exec_globals.update({
            "results": results,
            "_callbacks": _callbacks,
            "skip_map": skip_map,
            "cache": cache,
            "_scope_inputs": inputs,
            "_scope_state": _scope_get_state(node_id),
            "print": _capture_print,
        })
        # Inject input variables into globals so the user's code can use them directly
        _exec_globals.update(inputs)

        # Also create a locals dict with inputs + output vars initialized to None
        # Inject _scope_state into locals too so it's always findable by exec().
        # Without this, edge cases with persistent_locals or name resolution
        # order can cause NameError for _scope_state even though it's in globals.
        _scope_state_val = _scope_get_state(node_id)
        if persistent_locals and node_id and node_id in _scope_persist:
            _exec_locals = _scope_persist[node_id]
            # Update input values for the new tick
            _exec_locals.update(inputs)
            # Re-initialize output vars to None each tick
            for name in output_names:
                _exec_locals[name] = None
            # Ensure _scope_state is in persisted locals (it may not have been
            # on first run since it was resolved from globals)
            _exec_locals["_scope_state"] = _scope_state_val
        else:
            _exec_locals = dict(inputs)
            for name in output_names:
                _exec_locals[name] = None
            _exec_locals["_scope_state"] = _scope_state_val
            if persistent_locals and node_id:
                _scope_persist[node_id] = _exec_locals

    # ─── Wrap _transform_exec to share scope variables with inner nodes ───
    # Inner transform nodes run in their own isolated namespace via _transform_exec.
    # This wrapper injects the current scope local variables as inputs so they
    # are accessible, and copies back any modified values after execution.
    # Also injects _scope_state so inner nodes can access persistent scope state.
    _original_transform_exec = _exec_globals.get("_transform_exec")
    if _original_transform_exec is not None:
        def _scope_aware_transform_exec(code, _inputs, output_defs, _on_stdout=None):
            # Merge current scope locals into the inputs so inner code can see them
            merged = dict(_exec_locals)
            # Ensure _scope_state is available to inner transform nodes
            if "_scope_state" not in merged:
                merged["_scope_state"] = _exec_locals.get("_scope_state", _exec_globals.get("_scope_state", {}))
            merged.update(_inputs if _inputs else {})
            # Wrap child's stdout callback so each live line also feeds the scope's
            # capture and scope's own stdout stream (for real-time + aggregated log)
            _child_on_stdout = _on_stdout
            if _child_on_stdout and _scope_stdout_cb:
                def _merged_on_stdout(line):
                    _capture.write(line)
                    _child_on_stdout(line)
                    _scope_stdout_cb(line)
            elif _child_on_stdout:
                def _merged_on_stdout(line):
                    _capture.write(line)
                    _child_on_stdout(line)
            elif _scope_stdout_cb:
                def _merged_on_stdout(line):
                    _capture.write(line)
                    _scope_stdout_cb(line)
            else:
                def _merged_on_stdout(line):
                    _capture.write(line)
            # Call original _transform_exec with the merged stdout callback
            _t_outputs, _t_stdout, _t_error = _original_transform_exec(
                code, merged, output_defs, _merged_on_stdout
            )
            # Copy back any modified variables from the result
            # When output_defs is falsy, _transform_exec returns user vars
            # as _t_outputs.get("result") = {"var_name": value, ...}
            # When output_defs is non-empty, they're in _t_outputs.get("_all_vars")
            _t_result_val = _t_outputs.get("result") if isinstance(_t_outputs, dict) else None
            if isinstance(_t_result_val, dict):
                for _k, _v in _t_result_val.items():
                    if _k in _exec_locals:
                        _exec_locals[_k] = _v
            # Also check _all_vars (used when output_defs was non-empty)
            _t_all_vars = _t_outputs.get("_all_vars", {}) if isinstance(_t_outputs, dict) else {}
            for _k, _v in _t_all_vars.items():
                if _k in _exec_locals:
                    _exec_locals[_k] = _v
            # Finally, check for any out-<name> keys that match scope locals
            if isinstance(_t_outputs, dict):
                for _k, _v in _t_outputs.items():
                    if _k.startswith("out-"):
                        _var_name = _k[4:]
                        if _var_name in _exec_locals:
                            _exec_locals[_var_name] = _v
            return _t_outputs, _t_stdout, _t_error
        _exec_globals["_transform_exec"] = _scope_aware_transform_exec

    try:
        exec(code, _exec_globals, _exec_locals)
    except Exception as e:
        _error = f"{type(e).__name__}: {e}\n{_traceback.format_exc()}"

    _stdout_text = _capture.getvalue()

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

    return _outputs, _stdout_text, _error
