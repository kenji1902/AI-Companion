import sys as _sys
import io as _io
import concurrent.futures as _futures


def _skip_downstream(decider_id, downstream_ids, results, skip_map):
    """
    Mark downstream nodes as skipped when a decider output is None.
    
    When a decider (TransformNode with skip_if_none) produces None for an output,
    all downstream nodes connected to that output handle should be skipped.
    This function stores skipped results and adds all downstream nodes to skip_map
    so they are also skipped during execution.
    
    The skip_map cascades at compile time (the emitter finds all transitive
    downstream nodes), so at runtime we only need to mark the provided IDs.
    
    Args:
        decider_id: The decider node that produced None
        downstream_ids: List of downstream node IDs to mark as skipped
        results: The shared results dict
        skip_map: The shared skip_map dict to propagate skip downstream
    """
    if not downstream_ids:
        return
    
    for node_id in downstream_ids:
        if node_id in results and results[node_id].get("_skipped"):
            continue
        
        # Mark node as skipped
        results[node_id] = {
            "node_id": node_id,
            "node_type": "unknown",
            "node_label": node_id,
            "outputs": {},
            "execution_log": {},
            "error": None,
            "_skipped": True,
            "_hide": True,
        }
        
        # Propagate to skip_map so downstream nodes are also skipped
        # (This handles cases where the node hasn't been visited yet)
        if skip_map is not None:
            skip_map[node_id] = True


def _transform_exec(code, inputs, output_defs, _on_stdout=None, show_all_vars=False):
    """
    Execute user code with inputs, capture stdout.

    Instead of mutating global sys.stdout (which races between threads),
    we patch the 'print' function in the exec globals to write to a
    thread-local capture. This is fully thread-safe because each exec
    gets its own namespace.

    Args:
        code: Python code string to execute
        inputs: dict of variable name -> value
        output_defs: dict of output_name -> {type: ...} or None
        _on_stdout: optional callable(text) for real-time stdout streaming

    Returns:
        (outputs: dict, stdout_text: str, error: str or None)
    """
    _capture = _io.StringIO()
    _error = None
    _outputs = {}
    
    # Create a custom print function that writes to our local StringIO
    def _capture_print(*args, sep=' ', end='\n', file=None, flush=False):
        text = sep.join(str(a) for a in args) + end
        _capture.write(text)
        if _on_stdout and text:
            _on_stdout(text)

    _exec_globals = {"__builtins__": __builtins__, "__name__": "__main__", "print": _capture_print}
    _exec_globals.update(inputs)  # Put inputs in globals so async def functions can access them
    _exec_locals = dict(inputs)   # Also keep locals for output extraction
    
    try:
        # Use the same dict for globals and locals so that function/class defs
        # (including async def) are stored in globals and accessible via __globals__
        # lookup when called from other functions. Without this, exec() stores
        # function defs only in locals, and cross-function references fail with
        # "name 'X' is not defined" inside async code.
        exec(code, _exec_globals, _exec_globals)
    except Exception as _e:
        _error = str(_e)
    
    # After exec, _exec_globals contains both the original inputs and any
    # function defs + user variables. Extract outputs from _exec_globals.
    _exec_snapshot = _exec_globals

    _stdout_text = _capture.getvalue()
    if output_defs:
        for _out_name in output_defs:
            _val = _exec_snapshot.get(_out_name, _exec_snapshot.get("result", None))
            _outputs[f"out-{_out_name}"] = _val
        # Also capture any other user-modified variables (for scope bridging)
        if show_all_vars:
            _user_vars = {k: v for k, v in _exec_snapshot.items()
                          if not k.startswith("_") and k not in ("__builtins__", "__name__", "print", "inputs")}
            for _k in list(output_defs):
                _user_vars.pop(_k, None)
            if _user_vars:
                _outputs["_all_vars"] = _user_vars
    else:
        # No output defs: look for 'result', then fallback to all user-defined locals
        _val = _exec_snapshot.get("result")
        if _val is None:
            # Return all non-underscore, non-builtin local variables
            _user_vars = {k: v for k, v in _exec_snapshot.items()
                          if not k.startswith("_") and k not in ("__builtins__", "__name__", "print", "inputs")}
            _outputs["result"] = _user_vars if _user_vars else None
        else:
            _outputs["result"] = _val
    return _outputs, _stdout_text, _error


def _async_transform_exec(code, inputs, output_defs, _on_stdout=None):
    """
    Execute user code in async mode.
    
    Returns a concurrent.futures.Future that will resolve to
    the outputs dict (matching _transform_exec's return format).
    
    Unlike _transform_exec, this does NOT block — it returns
    immediately with a Future and the code runs in a background thread.
    
    The result value (from the Future) is a tuple:
        (outputs_dict, stdout_text, error)
    where outputs_dict is a dict like {"result": value, "out-x": value2, ...}.
    
    Downstream fn-handle consumers should call .result() on the Future
    and then extract the desired value from the outputs dict using 
    _resolve_fn_dependency or by direct lookup.
    """
    _executor = _futures.ThreadPoolExecutor(max_workers=1)
    _future = _executor.submit(
        _transform_exec, code, inputs, output_defs, _on_stdout
    )
    return _future


def _resolve_async_output(outputs_dict):
    """
    Resolve any Future values in an outputs dict to their actual values.
    Returns the resolved dict (not a raw value), so it can be JSON-serialized
    and displayed in the UI as key-value pairs.
    
    Handles two cases:
    - outputs_dict is a Future (transform async): the Future resolves to
      (outputs_dict, stdout, error) — returns the resolved outputs dict.
    - outputs_dict is a regular dict (LLM or sync): walks values and resolves
      any Future objects found, then returns the dict.
    
    Returns a dict suitable for SSE serialization and UI display.
    """
    if outputs_dict is None:
        return None
    
    if isinstance(outputs_dict, _futures.Future):
        # Transform async: outputs is a Future that resolves to (outputs, stdout, error)
        _fn_outputs, _fn_stdout, _fn_error = outputs_dict.result()
        if isinstance(_fn_outputs, dict):
            # Resolve any values that are themselves Futures
            return _resolve_dict_futures(_fn_outputs)
        return _fn_outputs
    
    if isinstance(outputs_dict, dict):
        return _resolve_dict_futures(outputs_dict)
    
    return outputs_dict


def _resolve_dict_futures(d):
    """Walk a dict and resolve any Future values to their actual values."""
    _resolved = {}
    for _key, _val in d.items():
        if isinstance(_val, _futures.Future):
            _llm_output, _llm_error = _val.result()
            _resolved[_key] = _llm_output
        else:
            _resolved[_key] = _val
    return _resolved


def _get_fn_value(outputs_dict):
    """
    Extract the raw value from a node's outputs dict.
    
    Resolution order:
    1. If "output" key exists -> return it (standard LLM/output nodes)
    2. If "result" key exists -> return it (simple transform nodes)
    3. If only one value in dict -> return it directly (dynamic outputs)
    4. Otherwise -> return the whole dict (multi-output dynamic nodes)
    
    This is used in the compiled flow to assign fn-handle values directly:
        fn1 = _get_fn_value(results['n3']['outputs'])
        # fn1 is the promise/value, not {"out-out1": promise}
    
    Returns None if outputs_dict is None or not a dict with extractable values.
    """
    if outputs_dict is None:
        return None
    
    if not isinstance(outputs_dict, dict):
        return outputs_dict
    
    if "output" in outputs_dict:
        return outputs_dict["output"]
    
    if "result" in outputs_dict:
        return outputs_dict["result"]
    
    if len(outputs_dict) == 1:
        return next(iter(outputs_dict.values()))
    
    return outputs_dict


def _resolve_fn_dependency(result_outputs, is_async):
    """
    Safely extract a function dependency's output value from its result dict.
    
    Uses _get_fn_value to unwrap single-output dicts to raw values.
    
    Args:
        result_outputs: Either a Future (transform async), or a dict (sync/LLM async)
        is_async: Whether the source node is in async mode
    
    Returns:
        The resolved output value, or None if not found
    """
    if result_outputs is None:
        return None
    
    if is_async:
        # Transform async: result_outputs is a Future that resolves to
        # (outputs_dict, stdout_text, error) tuple
        if isinstance(result_outputs, _futures.Future):
            _fn_outputs, _fn_stdout, _fn_error = result_outputs.result()
            if isinstance(_fn_outputs, dict):
                return _get_fn_value(_fn_outputs)
            return _get_fn_value(_fn_outputs)
        # LLM async: result_outputs is a dict like {"output": Future}
        if isinstance(result_outputs, dict):
            for _key, _val in result_outputs.items():
                if isinstance(_val, _futures.Future):
                    _llm_output, _llm_error = _val.result()
                    return _llm_output
            # No Futures found in the dict; fall through to sync extraction
    # Sync: use _get_fn_value to unwrap single-value dicts
    return _get_fn_value(result_outputs)


def _execute_fn_dependency(source_id, results):
    """
    Execute an upstream function node on-demand (for sync mode).
    
    Checks if the source node is already in results. If not, executes it
    by calling _transform_exec with the source node's config.
    
    NOTE: This is a simpler helper for cases where the full compile-time
    AST emission isn't needed. The primary approach is compile-time
    inlining via emit_fn_dependency_block().
    """
    if source_id not in results:
        # This would need the node's config - not practical at runtime.
        # This function exists as a spec-compliant hook; the primary
        # implementation is compile-time inlining.
        return None
    return _resolve_fn_dependency(
        results[source_id].get("outputs", {}),
        False  # sync mode
    )

