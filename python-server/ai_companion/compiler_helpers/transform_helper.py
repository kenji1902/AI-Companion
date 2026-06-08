import sys as _sys
import io as _io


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
    _exec_locals = dict(inputs)
    
    try:
        exec(code, _exec_globals, _exec_locals)
    except Exception as _e:
        _error = str(_e)

    _stdout_text = _capture.getvalue()
    if output_defs:
        for _out_name in output_defs:
            _val = _exec_locals.get(_out_name, _exec_locals.get("result", None))
            _outputs[f"out-{_out_name}"] = _val
    else:
        _outputs["result"] = _exec_locals.get("result", None)
    return _outputs, _stdout_text, _error

