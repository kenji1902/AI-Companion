"""
Splitter node executor.
Each output passes through the value of its corresponding input on the same row.
Variables and outputs are positionally matched: output[i] passes through input[i]'s value.
"""

from .base import BaseNodeExecutor


class SplitterNodeExecutor(BaseNodeExecutor):
    node_type = "splitterNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        var_names = list(var_defs.keys())

        outputs = {}
        for i, out_name in enumerate(output_defs):
            var_name = var_names[i] if i < len(var_names) else "default-input"
            outputs[f"out-{out_name}"] = inputs.get(var_name, inputs)

        if not output_defs:
            outputs["result"] = inputs

        return {
            "outputs": outputs,
            "log": {"stdout": "", "result": outputs},
            "error": None,
        }
