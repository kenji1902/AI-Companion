"""
Output node emitter.
Emits AST statements that pass through the first input value.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


class OutputEmitter(BaseEmitter):
    node_type = "outputNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        node_label = node.get("data", {}).get("label", "Output")

        stmts = []
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # _input_values = list(_inputs.values())
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_input_values", ctx=ast.Store())],
                value=ast.Call(
                    func=ast.Name(id="list", ctx=ast.Load()),
                    args=[
                        ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="_inputs", ctx=ast.Load()),
                                attr="values",
                                ctx=ast.Load(),
                            ),
                            args=[],
                            keywords=[],
                        )
                    ],
                    keywords=[],
                ),
            )
        )

        # _value = _input_values[0] if _input_values else None
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_value", ctx=ast.Store())],
                value=ast.IfExp(
                    test=ast.Name(id="_input_values", ctx=ast.Load()),
                    body=ast.Subscript(
                        value=ast.Name(id="_input_values", ctx=ast.Load()),
                        slice=ast.Constant(0),
                        ctx=ast.Load(),
                    ),
                    orelse=ast.Constant(None),
                ),
            )
        )

        # results["id"] = { ... }
        result_dict = make_result_dict(
            node_id, "outputNode", node_label,
            outputs_expr=ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_value", ctx=ast.Load())],
            ),
            log_expr=ast.Dict(
                keys=[ast.Constant("value")],
                values=[ast.Name(id="_value", ctx=ast.Load())],
            ),
            error_expr=ast.Constant(None),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts
