"""
Base executor class for all node types.
Subclasses override execute() and optionally execute_stream().
"""


class BaseNodeExecutor:
    """Base class for node executors."""

    node_type = "base"

    def execute(self, inputs: dict, config: dict) -> dict:
        """
        Execute the node and return results.

        Returns:
            dict with keys:
                - outputs: dict of output_name → value
                - log: dict of execution metadata
                - error: str or None
        """
        raise NotImplementedError(f"{self.node_type} must implement execute()")

    def execute_stream(self, inputs: dict, config: dict):
        """
        Execute the node with streaming stdout.
        Yields dicts:
            {"type": "stdout", "line": str}
            {"type": "result", "data": {...final result...}}

        Default implementation just calls execute() and yields the result.
        """
        result = self.execute(inputs, config)
        yield {"type": "result", "data": result}
