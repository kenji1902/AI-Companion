"""
Base emitter class for all node types.
Subclasses override emit() to produce lists of ast.stmt nodes
that will be assembled into a compiled pipeline script.
"""

import ast


class BaseEmitter:
    """Base class for node emitters."""

    node_type = "base"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict) -> list:
        """
        Emit AST statements for this node.

        Args:
            node_id: The unique ID of this node in the graph
            node: The full node data dict
            inputs_schema: list of (source_id, source_key, target_key, is_fallback)
            config: The node's config dict

        Returns:
            list[ast.stmt] - AST statements that, when executed, run this node's
            logic and store the result in results[node_id].
        """
        raise NotImplementedError(f"{self.node_type} must implement emit()")
