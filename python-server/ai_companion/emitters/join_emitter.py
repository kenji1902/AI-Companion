"""
Join node emitter.
Emits AST statements that run Python merge code with all upstream branch outputs.
Uses the AST builder API for concise, readable code.
"""

import ast
from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, subsc_store, dict_lit, if_not_in, compare,
    name, constant, lambda_def, tuple_lit,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    store_result,
    on_node_result_call,
)


class JoinEmitter(BaseEmitter):
    node_type = "joinNode"

    def emit(self, ctx: EmitContext) -> list:
        user_code = ctx.config.get("code", "")
        var_defs = ctx.config.get("inputs", {})
        output_defs = ctx.config.get("outputs", {})
        node_label = ctx.node.get("data", {}).get("label", "Join")

        stmts = []
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # Apply defaults
        for varname, vardef in var_defs.items():
            default_val = vardef.get("default", "")
            stmts.append(if_not_in(
                constant(varname), name("_inputs"),
                [assign(
                    [subsc_store(name("_inputs"), constant(varname))],
                    constant(default_val),
                )],
            ))

        # Build on_stdout lambda
        on_stdout = lambda_def(["line"], call(
            subsc("_callbacks", "on_node_stdout"),
            ctx.node_id, name("line"),
        )) if user_code else constant(None)

        # Build output defs dict
        if output_defs:
            output_defs_dict = dict_lit({
                k: dict_lit({"type": v.get("type", "string")})
                for k, v in output_defs.items()
            })
        else:
            output_defs_dict = constant(None)

        # Use the same _transform_exec helper for join code execution
        stmts.append(assign(
            ["_outputs", "_stdout_text", "_error"],
            call("_transform_exec",
                 constant(user_code), name("_inputs"),
                 output_defs_dict, on_stdout),
            unpack=True,
        ))

        # results["id"] = { ... }
        result_dict = dict_lit({
            "node_id": ctx.node_id,
            "node_type": "joinNode",
            "node_label": node_label,
            "outputs": name("_outputs"),
            "execution_log": dict_lit({
                "code": user_code,
                "stdout": name("_stdout_text"),
                "result": name("_outputs"),
            }),
            "error": name("_error"),
        })
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        return stmts


