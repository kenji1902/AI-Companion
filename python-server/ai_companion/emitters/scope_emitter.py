"""
Scope node emitter.
Emits AST statements that execute the scope's user code with {{Node_Blocks}}
replaced by the inner subgraph's emitted Python code.

The scope's code runs via exec() through a _scope_exec helper that:
- Injects resolved inputs as local variables
- Provides results, _callbacks, skip_map, cache to the exec frame
- Collects output variables after execution
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


SCOPE_BLOCK_PLACEHOLDER = "{{Node_Blocks}}"


class ScopeEmitter(BaseEmitter):
    node_type = "scopeNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        user_code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})
        node_label = node.get("data", {}).get("label", "Scope")

        # The compiler injects the inner subgraph's emitted code into config
        inner_code_str = config.get("_inner_code", "")

        stmts = []

        # Step 1: Resolve regular inputs (upstream connections) into _inputs dict
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Step 2: Apply defaults for variable inputs (like TransformEmitter)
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

        # Step 3: Build the combined code string (replace {{Node_Blocks}})
        if SCOPE_BLOCK_PLACEHOLDER in user_code:
            # Find the LAST occurrence's indentation (avoid replacing the one in comments)
            indent = ""
            for line in reversed(user_code.split("\n")):
                if SCOPE_BLOCK_PLACEHOLDER in line:
                    indent = line[:len(line) - len(line.lstrip())]
                    break
            if indent and inner_code_str:
                # Indent every line of inner_code_str (except empty lines)
                indented_inner = "\n".join(
                    (indent + line) if line.strip() else line
                    for line in inner_code_str.split("\n")
                )
            else:
                indented_inner = inner_code_str
            # Only replace the LAST occurrence (comment may also contain {{Node_Blocks}})
            before, after = user_code.rsplit(SCOPE_BLOCK_PLACEHOLDER, 1)
            full_code = before + indented_inner + after
        else:
            full_code = user_code

        # Step 4: Extract output variable names from output_defs
        output_names = list(output_defs.keys()) if output_defs else []

        # Step 5: Call _scope_exec with the combined code
        # (_outputs, _error) = _scope_exec(code, _inputs, output_names, results, _callbacks, skip_map, cache)
        stmts.append(
            ast.Assign(
                targets=[
                    ast.Tuple(
                        elts=[
                            ast.Name(id="_scope_outputs", ctx=ast.Store()),
                            ast.Name(id="_scope_error", ctx=ast.Store()),
                        ],
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Call(
                    func=ast.Name(id="_scope_exec", ctx=ast.Load()),
                    args=[
                        ast.Constant(full_code),
                        ast.Name(id="_inputs", ctx=ast.Load()),
                        ast.List(
                            elts=[ast.Constant(n) for n in output_names],
                            ctx=ast.Load(),
                        ),
                        ast.Name(id="results", ctx=ast.Load()),
                        ast.Name(id="_callbacks", ctx=ast.Load()),
                        ast.Name(id="skip_map", ctx=ast.Load()),
                        ast.Name(id="cache", ctx=ast.Load()),
                    ],
                    keywords=[],
                ),
            )
        )

        # Step 6: Store result
        result_dict = make_result_dict(
            node_id, "scopeNode", node_label,
            outputs_expr=ast.Name(id="_scope_outputs", ctx=ast.Load()),
            log_expr=ast.Dict(
                keys=[ast.Constant("code"), ast.Constant("stdout"), ast.Constant("result")],
                values=[
                    ast.Constant(full_code),
                    ast.Constant(""),
                    ast.Name(id="_scope_outputs", ctx=ast.Load()),
                ],
            ),
            error_expr=ast.Name(id="_scope_error", ctx=ast.Load()),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts
