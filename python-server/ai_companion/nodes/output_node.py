"""
Output node executor.
Passes through the first input value.
"""

from .base import BaseNodeExecutor


class OutputNodeExecutor(BaseNodeExecutor):
    node_type = "outputNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        input_values = list(inputs.values())
        value = input_values[0] if input_values else None
        return {
            "outputs": {"output": value},
            "log": {"value": value},
            "error": None,
        }
