"""
Transform node emitter.
Emits AST statements that execute user-provided Python code with resolved inputs,
captures stdout, and stores outputs.

Uses a helper function (_transform_exec) defined once in the preamble
to keep the emitted per-node code simple.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


class TransformEmitter(BaseEmitter):
    node_type = "transformNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict) -> list:
        user_code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        node_label = node.get("data", {}).get("label", "Transform")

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

        # Call the preamble-defined _transform_exec helper
        # Build _on_stdout = _callbacks.get("on_node_stdout")
        # ... then pass lambda line: _on_stdout(node_id, line) if _on_stdout else None
        _on_stdout_var = ast.IfExp(
            test=ast.Call(
                func=ast.Attribute(
                    value=ast.Name(id="_callbacks", ctx=ast.Load()),
                    attr="get",
                    ctx=ast.Load(),
                ),
                args=[ast.Constant("on_node_stdout")],
                keywords=[],
            ),
            body=ast.Lambda(
                args=ast.arguments(
                    posonlyargs=[],
                    args=[ast.arg(arg="line")],
                    kwonlyargs=[],
                    kw_defaults=[],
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
            orelse=ast.Constant(None),
        )
        # _outputs, _stdout_text, _error = _transform_exec(code, _inputs, output_defs, _on_stdout)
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
                        _on_stdout_var,
                    ],
                    keywords=[],
                ),
            )
        )
        # results["id"] = { ... }
        result_dict = make_result_dict(
            node_id, "transformNode", node_label,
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

