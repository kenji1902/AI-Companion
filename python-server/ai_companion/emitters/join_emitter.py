"""
Join node emitter.
Emits AST statements that run Python merge code with all upstream branch outputs.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


class JoinEmitter(BaseEmitter):
    node_type = "joinNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        user_code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        node_label = node.get("data", {}).get("label", "Join")

        stmts = []
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Apply defaults
        for varname, vardef in var_defs.items():
            default_val = vardef.get("default", "")
            stmts.append(
                ast.If(
                    test=ast.Compare(
                        left=ast.Constant(varname),
                        ops=[ast.NotIn()],
                        comparators=[ast.Name(id="_inputs", ctx=ast.Load())],
                    ),
                    body=[
                        ast.Assign(
                            targets=[
                                ast.Subscript(
                                    value=ast.Name(id="_inputs", ctx=ast.Load()),
                                    slice=ast.Constant(varname),
                                    ctx=ast.Store(),
                                )
                            ],
                            value=ast.Constant(default_val),
                        )
                    ],
                    orelse=[],
                )
            )

        # Use the same _transform_exec helper for join code execution
        stmts.append(
            ast.Assign(
                targets=[
                    ast.Tuple(
                        elts=[
                            ast.Name(id="_outputs", ctx=ast.Store()),
                            ast.Name(id="_stdout_text", ctx=ast.Store()),
                            ast.Name(id="_error", ctx=ast.Store()),
                        ],
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Call(
                    func=ast.Name(id="_transform_exec", ctx=ast.Load()),
                    args=[
                        ast.Constant(user_code),
                        ast.Name(id="_inputs", ctx=ast.Load()),
                        ast.Dict(
                            keys=[ast.Constant(k) for k in output_defs],
                            values=[ast.Dict(
                                keys=[ast.Constant("type")],
                                values=[ast.Constant(v.get("type", "string"))],
                            ) for v in output_defs.values()],
                        ) if output_defs else ast.Constant(None),
                    ],
                    keywords=[
                        ast.keyword(
                            arg="_on_stdout",
                            value=ast.Lambda(
                                args=ast.arguments(
                                    posonlyargs=[],
                                    args=[ast.arg(arg="line")],
                                    vararg=None,
                                    kwonlyargs=[],
                                    kw_defaults=[],
                                    kwarg=None,
                                    defaults=[],
                                ),
                                body=ast.Call(
                                    func=ast.Subscript(
                                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                        slice=ast.Constant("on_node_stdout"),
                                        ctx=ast.Load(),
                                    ),
                                    args=[ast.Constant(node_id), ast.Name(id="line", ctx=ast.Load())],
                                    keywords=[],
                                ),
                            ),
                        ) if user_code else ast.Constant(None),
                    ],
                ),
            )
        )

        result_dict = make_result_dict(
            node_id, "joinNode", node_label,
            outputs_expr=ast.Name(id="_outputs", ctx=ast.Load()),
            log_expr=ast.Dict(
                keys=[ast.Constant("code"), ast.Constant("stdout"), ast.Constant("result")],
                values=[
                    ast.Constant(user_code),
                    ast.Name(id="_stdout_text", ctx=ast.Load()),
                    ast.Name(id="_outputs", ctx=ast.Load()),
                ],
            ),
            error_expr=ast.Name(id="_error", ctx=ast.Load()),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts


