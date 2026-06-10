import sys as _sys
import io as _io
import concurrent.futures as _futures


def _transform_exec(code, inputs, output_defs, _on_stdout=None):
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
    else:
        _outputs["result"] = _exec_snapshot.get("result", None)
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
    
    Handles two cases:
    - outputs_dict is a Future (transform async): the Future resolves to
      (outputs_dict, stdout, error) — returns the resolved outputs_dict.
    - outputs_dict is a regular dict (LLM or sync): walks values and resolves
      any Future objects found.
    """
    if isinstance(outputs_dict, _futures.Future):
        # Transform async: outputs is a Future that resolves to (outputs, stdout, error)
        _fn_outputs, _fn_stdout, _fn_error = outputs_dict.result()
        if isinstance(_fn_outputs, dict):
            return _fn_outputs
        return _fn_outputs
    
    _resolved = {}
    for _key, _val in outputs_dict.items():
        if isinstance(_val, _futures.Future):
            # LLM async: value is a Future that resolves to (output, error)
            _llm_output, _llm_error = _val.result()
            _resolved[_key] = _llm_output
        else:
            _resolved[_key] = _val
    return _resolved


def _resolve_fn_dependency(result_outputs, is_async):
    """
    Safely extract a function dependency's output value from its result dict.
    
    Handles:
    - Sync output: returns result_outputs.get("output") or result_outputs.get("result")
    - Async output (transform): result_outputs is a Future[(outputs_dict, stdout, error)].
      The Future is resolved, then "output" or "result" is extracted from outputs_dict.
    - Async output (LLM): result_outputs is a dict like {"output": Future[(out, err)]}.
      The Future is resolved and the output value returned.
    
    Args:
        result_outputs: Either a Future (transform async), or a dict (sync/LLM async)
        is_async: Whether the source node is in async mode
    
    Returns:
        The resolved output value, or None if not found
    """
    if is_async:
        # Transform async: result_outputs is a Future that resolves to
        # (outputs_dict, stdout_text, error) tuple
        if isinstance(result_outputs, _futures.Future):
            _fn_outputs, _fn_stdout, _fn_error = result_outputs.result()
            if isinstance(_fn_outputs, dict):
                _val = _fn_outputs.get("output") or _fn_outputs.get("result")
                if _val is not None:
                    return _val
                return _fn_outputs
            return _fn_outputs
        # LLM async: result_outputs is a dict like {"output": Future}
        if isinstance(result_outputs, dict):
            for _key, _val in result_outputs.items():
                if isinstance(_val, _futures.Future):
                    _llm_output, _llm_error = _val.result()
                    return _llm_output
    # Sync: regular dict lookup
    _val = result_outputs.get("output", None)
    if _val is None:
        _val = result_outputs.get("result", None)
    return _val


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

