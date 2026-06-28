"""
Base emitter class for all node types.
Subclasses override emit() to produce lists of ast.stmt nodes
that will be assembled into a compiled pipeline script.
"""

import ast


from .context import EmitContext


class BaseEmitter:
    """Base class for node emitters."""

    node_type = "base"

    def emit(self, ctx: EmitContext) -> list:
        """
        Emit AST statements for this node.

        Args:
            ctx: EmitContext with all parameters for this node's emission.
                 Access via ctx.node_id, ctx.node, ctx.inputs_schema,
                 ctx.config, ctx.node_map, ctx.function_handles, etc.

        Returns:
            list[ast.stmt] - AST statements that, when executed, run this node's
            logic and store the result in results[node_id].
        """
        raise NotImplementedError(f"{self.node_type} must implement emit()")

