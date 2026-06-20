"""
Input node emitter.
Emits AST statements that return the node's description/prompt as output.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import make_result_dict, store_result, on_node_result_call


class InputEmitter(BaseEmitter):
    node_type = "inputNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        description = config.get("description", "")
        value = description or f"[{self.node_type}]"
        node_label = node.get("data", {}).get("label", "Input")

        stmts = []

        # _input_value = "..."
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_input_value", ctx=ast.Store())],
                value=ast.Constant(value),
            )
        )

        # results["id"] = { ... }
        result_dict = make_result_dict(
            node_id, "inputNode", node_label,
            outputs_expr=ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_input_value", ctx=ast.Load())],
            ),
            log_expr=ast.Dict(
                keys=[ast.Constant("value")],
                values=[ast.Name(id="_input_value", ctx=ast.Load())],
            ),
            error_expr=ast.Constant(None),
        )
        stmts.append(store_result(node_id, result_dict))

        # if _callbacks.get("on_node_result"): ...
        stmts.append(on_node_result_call(node_id))

        return stmts
