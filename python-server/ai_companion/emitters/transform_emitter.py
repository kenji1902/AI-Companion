"""
Transform node emitter.
Emits AST statements that execute user-provided Python code with resolved inputs,
captures stdout, and stores outputs. Supports function handles (fn-handles) for
on-demand upstream node execution and async mode.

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
from ..emitter_fn_deps import emit_fn_dependency_block, FN_PREFIX


class TransformEmitter(BaseEmitter):
    node_type = "transformNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None) -> list:
        user_code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        node_label = node.get("data", {}).get("label", "Transform")
        async_mode = config.get("asyncMode", False)

        stmts = []

        # Step 1: Resolve regular inputs (non-fn handles)
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Step 2: If this node has function handles, emit inline upstream execution
        if function_handles:
            for source_id, fn_name, is_async in function_handles:
                fn_stmts = emit_fn_dependency_block(
                    source_id, fn_name, is_async,
                    node_map, fn_schemas_map, async_output_map,
                    function_handle_map=function_handle_map,
                )
                stmts.extend(fn_stmts)

        # Step 3: Apply defaults for variable inputs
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

        # Step 4: Build the on_stdout lambda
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

        # Build output_defs dict
        output_defs_dict = None
        if output_defs:
            output_defs_dict = ast.Dict(
                keys=[ast.Constant(k) for k in output_defs],
                values=[ast.Dict(
                    keys=[ast.Constant("type")],
                    values=[ast.Constant(v.get("type", "string"))],
                ) for v in output_defs.values()],
            )

        # Step 5: Execute (async or sync)
        if async_mode:
            # Async mode: store the Future as the outputs value.
            # The Future resolves to (outputs_dict, stdout, error) tuple.
            # Downstream fn-handles consume via _resolve_fn_dependency.
            # The route layer resolves Futures before sending via SSE.
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_result_future", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Name(id="_async_transform_exec", ctx=ast.Load()),
                        args=[
                            ast.Constant(user_code),
                            ast.Name(id="_inputs", ctx=ast.Load()),
                            output_defs_dict or ast.Constant(None),
                            _on_stdout_var,
                        ],
                        keywords=[],
                    ),
                )
            )

            result_dict = make_result_dict(
                node_id, "transformNode", node_label,
                outputs_expr=ast.Name(id="_result_future", ctx=ast.Load()),
                log_expr=ast.Dict(
                    keys=[ast.Constant("code"), ast.Constant("stdout"), ast.Constant("result")],
                    values=[
                        ast.Constant(user_code),
                        ast.Constant(""),
                        ast.Constant(None),
                    ],
                ),
                error_expr=ast.Constant(None),
            )
            stmts.append(store_result(node_id, result_dict))
            stmts.append(on_node_result_call(node_id))
        else:
            # Sync mode: execute immediately and store resolved values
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
                            output_defs_dict or ast.Constant(None),
                            _on_stdout_var,
                        ],
                        keywords=[],
                    ),
                )
            )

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
