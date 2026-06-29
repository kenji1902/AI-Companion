"""
Output node emitter.
Emits AST statements that pass through the first input value.
Uses the AST builder API for concise, readable code.
"""

from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, dict_lit, if_stmt,
    name, constant, getattr_chain,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    store_result,
    on_node_result_call,
)


class OutputEmitter(BaseEmitter):
    node_type = "outputNode"

    def emit(self, ctx: EmitContext) -> list:
        node_label = ctx.node.get("data", {}).get("label", "Output")

        stmts = []
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # _input_values = list(_inputs.values())
        stmts.append(
            assign("_input_values",
                   call("list", call(getattr_chain("_inputs", "values"))))
        )

        # _value = _input_values[0] if _input_values else None
        import ast
        stmts.append(
            ast.Assign(
                targets=[name("_value", "store")],
                value=ast.IfExp(
                    test=name("_input_values"),
                    body=subsc("_input_values", 0),
                    orelse=constant(None),
                ),
            )
        )

        # results["id"] = { ... }
        result_dict = dict_lit({
            "node_id": ctx.node_id,
            "node_type": "outputNode",
            "node_label": node_label,
            "outputs": dict_lit({"output": name("_value")}),
            "execution_log": dict_lit({"value": name("_value")}),
            "error": None,
        })
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        return stmts
