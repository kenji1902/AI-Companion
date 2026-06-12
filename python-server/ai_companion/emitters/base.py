"""
Base emitter class for all node types.
Subclasses override emit() to produce lists of ast.stmt nodes
that will be assembled into a compiled pipeline script.
"""

import ast


class BaseEmitter:
    """Base class for node emitters."""

    node_type = "base"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        """
        Emit AST statements for this node.

        Args:
            node_id: The unique ID of this node in the graph
            node: The full node data dict
            inputs_schema: list of (source_id, source_key, target_key, is_fallback)
            config: The node's config dict
            function_handles: Optional list of (source_id, fn_name, is_async) tuples
            node_map: Optional node map for resolving function dependencies
            fn_schemas_map: Optional schemas map for function dependencies
            async_output_map: Optional map of async source nodes
            function_handle_map: Optional map of node -> fn-handles (for recursive resolution)
            regular_schemas_map: Optional map of regular (non-fn) schemas
            voice_config: Optional dict with TTS config (ttsUrl, ttsApiKey, ttsModel, ttsVoice)

        Returns:
            list[ast.stmt] - AST statements that, when executed, run this node's
            logic and store the result in results[node_id].
        """
        raise NotImplementedError(f"{self.node_type} must implement emit()")

