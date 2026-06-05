"""
Splitter node executor.
Simply passes the input data through to all output branches.
The parallelism is handled by the graph resolver (Node.js side).
"""

from .base import BaseNodeExecutor


class SplitterNodeExecutor(BaseNodeExecutor):
    node_type = "splitterNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        """
        Execute splitter node.
        Returns the same input data for each output branch.
        The resolver handles fanning out to parallel branches.
        """
        output_defs = config.get("outputs", {})

        # Pass all inputs through as-is for each output branch
        outputs = {}
        for out_name in output_defs:
            outputs[f"out-{out_name}"] = inputs.get("default-input", inputs)

        if not output_defs:
            outputs["result"] = inputs.get("default-input", inputs)

        return {
            "outputs": outputs,
            "log": {"stdout": "", "result": outputs},
            "error": None,
        }
