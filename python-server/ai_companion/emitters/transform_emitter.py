"""
Transform node emitter.
Emits AST statements that execute user-provided Python code with resolved inputs,
captures stdout, and stores outputs. Supports function handles (fn-handles) for
on-demand upstream node execution and async mode.
Uses the AST builder API for concise, readable code.
"""

import ast
from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, subsc_store, dict_lit, compare,
    if_stmt, name, constant, lambda_def, tuple_lit, list_lit,
    getattr_chain,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)
from ..utils.emitter_fn_deps import emit_fn_dependency_block


class TransformEmitter(BaseEmitter):
    node_type = "transformNode"

    def emit(self, ctx: EmitContext) -> list:
        user_code = ctx.config.get("code", "")
        var_defs = ctx.config.get("inputs", {})
        output_defs = ctx.config.get("outputs", {})
        node_label = ctx.node.get("data", {}).get("label", "Transform")
        async_mode = ctx.config.get("asyncMode", False)
        show_all_vars = ctx.config.get("showAllVars", False)

        stmts = []

        # Step 1: Resolve regular inputs (non-fn handles)
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # Step 2: If this node has function handles, emit inline upstream execution
        if ctx.function_handles:
            for source_id, fn_name, is_async in ctx.function_handles:
                fn_stmts = emit_fn_dependency_block(
                    source_id, fn_name, is_async,
                    ctx.node_map, ctx.fn_schemas_map, ctx.async_output_map,
                    function_handle_map=ctx.function_handle_map,
                )
                stmts.extend(fn_stmts)

        # Step 3: Apply defaults for variable inputs
        for varname, vardef in var_defs.items():
            default_val = vardef.get("default", "")
            stmts.append(if_stmt(
                compare(constant(varname), "not in", [name("_inputs")]),
                [assign(
                    [subsc_store(name("_inputs"), constant(varname))],
                    constant(default_val),
                )],
            ))

        # Step 4: Build the on_stdout lambda
        _on_stdout_var = ast.IfExp(
            test=call(getattr_chain("_callbacks", "get"), constant("on_node_stdout")),
            body=lambda_def(["line"], call(
                subsc("_callbacks", "on_node_stdout"),
                constant(ctx.node_id), name("line"),
            )),
            orelse=constant(None),
        )

        # Build output_defs dict
        output_defs_dict = None
        if output_defs:
            output_defs_dict = ast.Dict(
                keys=[constant(k) for k in output_defs],
                values=[dict_lit({"type": v.get("type", "string")})
                        for v in output_defs.values()],
            )

        # Step 5: Execute (async or sync)
        if async_mode:
            stmts.append(assign(
                "_result_future",
                call("_async_transform_exec",
                     constant(user_code), name("_inputs"),
                     output_defs_dict or constant(None), _on_stdout_var),
            ))

            result_dict = make_result_dict(
                ctx.node_id, "transformNode", node_label,
                outputs_expr=name("_result_future"),
                log_expr=dict_lit({
                    "code": user_code,
                    "stdout": "",
                    "result": None,
                }),
                error_expr=constant(None),
            )
            stmts.append(store_result(ctx.node_id, result_dict))
            stmts.append(on_node_result_call(ctx.node_id))
        else:
            # Sync mode: execute immediately and store resolved values
            stmts.append(assign(
                ["_outputs", "_stdout_text", "_error"],
                call("_transform_exec",
                     constant(user_code), name("_inputs"),
                     output_defs_dict or constant(None), _on_stdout_var,
                     show_all_vars=constant(show_all_vars)),
                unpack=True,
            ))

            result_dict = make_result_dict(
                ctx.node_id, "transformNode", node_label,
                outputs_expr=name("_outputs"),
                log_expr=dict_lit({
                    "code": user_code,
                    "stdout": name("_stdout_text"),
                    "result": name("_outputs"),
                }),
                error_expr=name("_error"),
            )
            stmts.append(store_result(ctx.node_id, result_dict))
            stmts.append(on_node_result_call(ctx.node_id))

            # Step 6: skip_if_none — check each output and skip downstream if None
            decider_stmts = self._emit_skip_if_none_checks(
                ctx.node_id, output_defs, ctx.node_map
            )
            stmts.extend(decider_stmts)

        return stmts

    def _emit_skip_if_none_checks(self, node_id, output_defs, node_map):
        """
        Emit AST statements that check each output with skip_if_none=true.
        """
        stmts = []

        if not output_defs or not node_map:
            return stmts

        entry = node_map.get(node_id)
        if not entry:
            return stmts

        skip_if_none_outputs = {}
        for out_name, out_def in output_defs.items():
            if out_def.get("skip_if_none", False):
                skip_if_none_outputs[out_name] = []

        if not skip_if_none_outputs:
            return stmts

        from ..utils.graph_utils import find_downstream_nodes

        out_handle_prefix = "out-"
        for edge in entry["downstream_edges"]:
            source_handle = edge.get("sourceHandle", "")
            target = edge.get("target", "")
            if not source_handle.startswith(out_handle_prefix):
                continue
            out_name = source_handle[len(out_handle_prefix):]
            if out_name in skip_if_none_outputs:
                skip_if_none_outputs[out_name].append(target)

        for out_name in list(skip_if_none_outputs.keys()):
            immediate = skip_if_none_outputs[out_name][:]
            all_to_skip = set(immediate)
            for did in immediate:
                downstream_set = find_downstream_nodes(did, node_map)
                all_to_skip.update(downstream_set)
            skip_if_none_outputs[out_name] = list(all_to_skip)

        for out_name, downstream_ids in skip_if_none_outputs.items():
            if not downstream_ids:
                continue

            stmts.append(if_stmt(
                compare(
                    call(getattr_chain("_outputs", "get"), constant(f"out-{out_name}")),
                    "is",
                    [constant(None)],
                ),
                [
                    ast.Expr(value=call("_skip_downstream",
                        constant(node_id),
                        list_lit([constant(did) for did in downstream_ids]),
                        name("results"), name("skip_map"),
                    ))
                ],
            ))

        return stmts
