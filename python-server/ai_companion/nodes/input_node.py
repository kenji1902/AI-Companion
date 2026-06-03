"""
Input node executor.
Returns its description/prompt as output.
"""

from .base import BaseNodeExecutor


class InputNodeExecutor(BaseNodeExecutor):
    node_type = "inputNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        value = config.get("description", "") or f"[{self.node_type}]"
        return {
            "outputs": {"output": value},
            "log": {"value": value},
            "error": None,
        }
