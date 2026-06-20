"""
Splitter node emitter.
Emits AST statements that execute the splitter (pass-through).
Branch spawning is handled by the PipelineCompiler, not the emitter itself.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


class SplitterEmitter(BaseEmitter):
    node_type = "splitterNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        node_label = node.get("data", {}).get("label", "Splitter")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        var_names = list(var_defs.keys())

        stmts = []
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Build outputs dict: route each input variable to its corresponding output.
        # A splitter is a pass-through - it maps N inputs to N outputs.
        # The output keys come from the config; each gets the value of the
        # corresponding input variable (matched by position, or by name if
        # the output name matches an input name).
        output_keys = []
        output_values = []
        if output_defs and var_names:
            for i, out_name in enumerate(output_defs):
                output_keys.append(ast.Constant(f"out-{out_name}"))
                # Try to match by name first, then by position
                if out_name in var_names:
                    matched_var = out_name
                elif i < len(var_names):
                    matched_var = var_names[i]
                else:
                    matched_var = var_names[0]  # fallback
                output_values.append(
                    ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="_inputs", ctx=ast.Load()),
                            attr="get",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Constant(matched_var), ast.Constant(None)],
                        keywords=[],
                    )
                )
            outputs_expr = ast.Dict(keys=output_keys, values=output_values)
        elif output_defs:
            # No inputs defined, but outputs exist - use _inputs dict as-is
            for out_name in output_defs:
                output_keys.append(ast.Constant(f"out-{out_name}"))
                output_values.append(ast.Name(id="_inputs", ctx=ast.Load()))
            outputs_expr = ast.Dict(keys=output_keys, values=output_values)
        else:
            outputs_expr = ast.Dict(
                keys=[ast.Constant("result")],
                values=[ast.Name(id="_inputs", ctx=ast.Load())],
            )

        # _outputs = {...}
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_outputs", ctx=ast.Store())],
                value=outputs_expr,
            )
        )

        result_dict = make_result_dict(
            node_id, "splitterNode", node_label,
            outputs_expr=ast.Name(id="_outputs", ctx=ast.Load()),
            log_expr=ast.Dict(
                keys=[ast.Constant("stdout"), ast.Constant("result")],
                values=[ast.Constant(""), ast.Name(id="_outputs", ctx=ast.Load())],
            ),
            error_expr=ast.Constant(None),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts


