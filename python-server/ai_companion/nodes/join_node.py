"""
Join node executor.
Runs Python merge code with all upstream branch outputs as input variables.
"""

import sys
import io

from .base import BaseNodeExecutor


class JoinNodeExecutor(BaseNodeExecutor):
    node_type = "joinNode"

    def execute(self, inputs: dict, config: dict) -> dict:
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
