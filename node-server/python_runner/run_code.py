"""
Standalone Python script that executes user-provided code (e.g., from transform nodes).
Called as a subprocess by the Node.js server.

Protocol:
  - Each captured stdout line is printed as: __STDOUT__:<line>
  - Each intermediate output change is printed as: __OUTPUT__:{...}
  - The final result JSON is printed as: __RESULT__:{...}
  - Errors go to stderr as usual

Receives JSON via stdin:
{
  "code": "result = int(a) + int(b)",
  "inputs": { "a": "10", "b": "20" },
  "var_defs": { "a": { "type": "any", "default": "" }, ... },
  "output_defs": { "result": { "type": "any" }, ... }
}
"""
import sys
import json
import os
import traceback

# File descriptor for the real stdout (fd 1) — used for marker output
# to bypass our custom stdout wrapper and avoid recursion.
_REAL_STDOUT_FD = os.fdopen(os.dup(1), "w", buffering=1)

def _emit_marker(marker, text=""):
    """Write a __MARKER__: line directly to real stdout."""
    _REAL_STDOUT_FD.write(f"{marker}:{text}\n")
    _REAL_STDOUT_FD.flush()

class StreamOut:
    """Replacement stdout that captures user print() calls and emits them as __STDOUT__ markers."""
    _buffer = ""

    def write(self, s):
        self._buffer += s
        while "\n" in self._buffer:
            idx = self._buffer.index("\n")
            line = self._buffer[:idx]
            self._buffer = self._buffer[idx + 1:]
            _emit_marker("__STDOUT__", line)

    def flush(self):
        if self._buffer:
            _emit_marker("__STDOUT__", self._buffer)
            self._buffer = ""

def main():
    payload = json.loads(sys.stdin.read())

    code = payload.get("code", "")
    inputs = payload.get("inputs", {})
    var_defs = payload.get("var_defs", {})
    output_defs = payload.get("output_defs", {})
    output_names = list(output_defs.keys())

    # Merge inputs with defaults
    local_scope = dict(inputs)
    for varname, vardef in var_defs.items():
        if varname not in local_scope:
            local_scope[varname] = vardef.get("default", "")

    old_stdout = sys.stdout
    sys.stdout = StreamOut()

    error = None

    # Track last seen output values to detect changes
    last_outputs = {}

    def emit_if_changed():
        """Check outputs and emit __OUTPUT__ if any changed."""
        outputs = {}
        changed = False
        for name in output_names:
            val = local_scope.get(name, local_scope.get("result", None))
            outputs[f"out-{name}"] = val
            prev = last_outputs.get(name)
            if val != prev:
                changed = True
                last_outputs[name] = val
        if changed and output_names:
            _emit_marker("__OUTPUT__", json.dumps({"outputs": outputs}))

    try:
        # Use sys.settrace to check outputs after each line of code
        def trace_calls(frame, event, arg):
            if event == 'line':
                # Check outputs after each executed line
                emit_if_changed()
            return trace_calls

        sys.settrace(trace_calls)
        exec(code, {"__builtins__": __builtins__}, local_scope)
        # Final check after execution completes
        emit_if_changed()
    except Exception as e:
        error = str(e) + "\n" + traceback.format_exc()
    finally:
        sys.settrace(None)
        sys.stdout = old_stdout

    outputs = {}
    for name in output_names:
        val = local_scope.get(name, local_scope.get("result", None))
        outputs[f"out-{name}"] = val

    if not output_names:
        outputs["result"] = local_scope.get("result", None)

    result = {
        "outputs": outputs,
        "error": error,
    }

    _emit_marker("__RESULT__", json.dumps(result))

if __name__ == "__main__":
    main()
