"""
Splitter node emitter.
Emits AST statements that execute the splitter (pass-through).
Branch spawning is handled by the PipelineCompiler, not the emitter itself.
Uses the AST builder API for concise, readable code.
"""

import ast
from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, dict_lit, name, constant, getattr_chain,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    store_result,
    on_node_result_call,
)


class SplitterEmitter(BaseEmitter):
    node_type = "splitterNode"

    def emit(self, ctx: EmitContext) -> list:
        node_label = ctx.node.get("data", {}).get("label", "Splitter")
        var_defs = ctx.config.get("inputs", {})
        output_defs = ctx.config.get("outputs", {})
        var_names = list(var_defs.keys())

        stmts = []
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # Build outputs dict: route each input variable to its corresponding output.
        # A splitter is a pass-through - it maps N inputs to N outputs.
        if output_defs and var_names:
            # Build dict with _inputs.get(var) for each output
            keys = [constant(f"out-{out_name}") for out_name in output_defs]
            values = []
            for i, out_name in enumerate(output_defs):
                if out_name in var_names:
                    matched_var = out_name
                elif i < len(var_names):
                    matched_var = var_names[i]
                else:
                    matched_var = var_names[0]
                values.append(call(
                    getattr_chain("_inputs", "get"),
                    constant(matched_var), constant(None),
                ))
            outputs_expr = ast.Dict(keys=keys, values=values)
        elif output_defs:
            keys = [constant(f"out-{out_name}") for out_name in output_defs]
            values = [name("_inputs") for _ in output_defs]
            outputs_expr = ast.Dict(keys=keys, values=values)
        else:
            outputs_expr = dict_lit({"result": name("_inputs")})

        # _outputs = outputs_expr
        stmts.append(assign("_outputs", outputs_expr))

        # results["id"] = { ... }
        result_dict = dict_lit({
            "node_id": ctx.node_id,
            "node_type": "splitterNode",
            "node_label": node_label,
            "outputs": name("_outputs"),
            "execution_log": dict_lit({
                "stdout": "",
                "result": name("_outputs"),
            }),
            "error": None,
        })
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        return stmts


