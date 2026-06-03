"""
Transform node executor.
Executes user-provided Python code with resolved inputs as local variables.
Supports streaming stdout for real-time output.
"""

import sys
import io
import threading

from .base import BaseNodeExecutor


class TransformNodeExecutor(BaseNodeExecutor):
    node_type = "transformNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        """
        Execute transform node Python code.
        Returns all outputs after execution completes.
        """
        code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})

        local_scope = dict(inputs)
        for varname, vardef in var_defs.items():
            if varname not in local_scope:
                local_scope[varname] = vardef.get("default", "")

        old_stdout = sys.stdout
        captured_output = io.StringIO()
        sys.stdout = captured_output

        exec_globals = {"__builtins__": __builtins__}
        exec_locals = local_scope.copy()

        error = None
        try:
            exec(code, exec_globals, exec_locals)
        except Exception as e:
            error = str(e)
        finally:
            sys.stdout = old_stdout

        stdout_text = captured_output.getvalue()

        outputs = {}
        for out_name in output_defs:
            val = exec_locals.get(out_name, exec_locals.get("result", None))
            outputs[f"out-{out_name}"] = val

        if not output_defs:
            outputs["result"] = exec_locals.get("result", None)

        return {
            "outputs": outputs,
            "log": {"code": code, "stdout": stdout_text, "result": outputs},
            "error": error,
        }

    def execute_stream(self, inputs: dict, config: dict):
        """
        Execute with streaming stdout.
        Yields stdout lines as they're produced, then the final result.
        """
        code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})

        local_scope = dict(inputs)
        for varname, vardef in var_defs.items():
            if varname not in local_scope:
                local_scope[varname] = vardef.get("default", "")

        line_queue = []
        event = threading.Event()

        class StreamOut:
            _buffer = ""

            def write(self, s):
                self._buffer += s
                while "\n" in self._buffer:
                    idx = self._buffer.index("\n")
                    line = self._buffer[:idx]
                    self._buffer = self._buffer[idx + 1:]
                    line_queue.append(line)
                    event.set()

            def flush(self):
                if self._buffer:
                    line_queue.append(self._buffer)
                    self._buffer = ""
                    event.set()

        old_stdout = sys.stdout
        sys.stdout = StreamOut()

        exec_globals = {"__builtins__": __builtins__}
        exec_locals = local_scope.copy()
        error = None
        outputs = {}

        exec_done = threading.Event()
        exec_result = {}

        def run_exec():
            try:
                exec(code, exec_globals, exec_locals)
                exec_result["ok"] = True
            except Exception as e:
                exec_result["ok"] = False
                exec_result["error"] = str(e)
            finally:
                exec_done.set()

        t = threading.Thread(target=run_exec, daemon=True)
        t.start()

        # Yield stdout lines as they arrive
        while not exec_done.is_set() or line_queue:
            if line_queue:
                lines_to_send = list(line_queue)
                line_queue.clear()
                for l in lines_to_send:
                    yield {"type": "stdout", "line": l}
            else:
                event.wait(timeout=0.05)
                event.clear()

        if exec_result.get("ok"):
            for out_name in output_defs:
                val = exec_locals.get(out_name, exec_locals.get("result", None))
                outputs[f"out-{out_name}"] = val
            if not output_defs:
                outputs["result"] = exec_locals.get("result", None)
        else:
            error = exec_result.get("error", "Unknown error")

        sys.stdout = old_stdout

        result = {
            "outputs": outputs,
            "log": {"code": code, "stdout": "", "result": outputs},
            "error": error,
        }
        yield {"type": "result", "data": result}
