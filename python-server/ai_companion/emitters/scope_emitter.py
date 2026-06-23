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
        persistent_locals = config.get("persistentLocals", False)
        persistent_vars = config.get("persistentVars", [])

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

        # Extract output variable names (needed before Step 3 for live reporting)
        output_names = list(output_defs.keys()) if output_defs else []

        # Step 3: Build the combined code string (replace {{Node_Blocks}})
        if SCOPE_BLOCK_PLACEHOLDER in user_code:
            # Find the LAST non-comment occurrence of {{Node_Blocks}}
            # (skip occurrences that are in comments)
            lines = user_code.split("\n")
            target_line_idx = -1
            for i in range(len(lines) - 1, -1, -1):
                stripped = lines[i].strip()
                if SCOPE_BLOCK_PLACEHOLDER in stripped and not stripped.startswith("#"):
                    target_line_idx = i
                    break

            if target_line_idx >= 0:
                # Found a non-comment occurrence — replace it with inner code
                target_line = lines[target_line_idx]
                indent = target_line[:len(target_line) - len(target_line.lstrip())]
                if indent and inner_code_str:
                    indented_inner = "\n".join(
                        (indent + line) if line.strip() else line
                        for line in inner_code_str.split("\n")
                    )
                else:
                    indented_inner = inner_code_str
                # Replace only the LAST non-comment occurrence.
                before, after = user_code.rsplit(SCOPE_BLOCK_PLACEHOLDER, 1)
                # Also inject live result reporting code right after the inner
                # subgraph code, so the scope's result is stored and the
                # on_node_result callback fires on EVERY while-loop iteration
                # (critical for autoRun=False where _scope_exec blocks forever).
                _live_report_lines = []
                if output_names:
                    _out_items = ", ".join(
                        f"\"out-{n}\": {n}" for n in output_names
                    )
                    _live_report_lines.append(
                        f"results['{node_id}'] = {{'node_id': '{node_id}', 'node_type': 'scopeNode', 'outputs': {{{_out_items}}}}}"
                    )
                    _live_report_lines.append(
                        f"_callbacks.get('on_node_result', lambda _: None)(results['{node_id}'])"
                    )
                # Build persistent var save code (injected inside the loop)
                _pv_save_code_inner = ""
                if persistent_vars:
                    _pv_save_lines = ["# Auto: save persistent state"]
                    for _pv in persistent_vars:
                        _pv_name = _pv.get("name", "")
                        if not _pv_name:
                            continue
                        _pv_save_lines.append(
                            f"_scope_state['{_pv_name}'] = {_pv_name}"
                        )
                    _pv_save_inner_raw = "\n".join(_pv_save_lines)
                    _pv_save_code_inner = "\n" + "\n".join(
                        (indent + line) if line.strip() else line
                        for line in _pv_save_inner_raw.split("\n")
                    )

                _live_report_code = "\n" + "\n".join(
                    (indent + line) if line.strip() else line
                    for line in _live_report_lines
                ) if _live_report_lines else ""
                full_code = before + indented_inner + _live_report_code + _pv_save_code_inner + after
            else:
                # Only found in comments — don't replace, use code as-is
                full_code = user_code

        # Step 4: Inject persistent state variable init code at the top,
        # and save-back code at the bottom (catch for non-loop scopes).
        if persistent_vars:
            _pv_init_lines = ["# Auto: persistent state variables"]
            _pv_save_lines = ["# Auto: save persistent state"]
            for _pv in persistent_vars:
                _pv_name = _pv.get("name", "")
                _pv_default = _pv.get("default", "")
                if not _pv_name:
                    continue
                _pv_init_lines.append(
                    f"if '{_pv_name}' not in _scope_state:"
                )
                # Use raw default as a Python expression, so values like
                # "bytearray()", "0", "[]", "{}" work as actual Python code.
                # An empty string default becomes "" (empty string literal).
                _pv_default_expr = _pv_default if _pv_default else '""'
                _pv_init_lines.append(
                    f"    _scope_state['{_pv_name}'] = {_pv_default_expr}"
                )
                _pv_init_lines.append(
                    f"{_pv_name} = _scope_state['{_pv_name}']"
                )
                _pv_init_lines.append("")
                _pv_save_lines.append(
                    f"_scope_state['{_pv_name}'] = {_pv_name}"
                )
            _pv_init_code = "\n".join(_pv_init_lines)
            _pv_save_code = "\n" + "\n".join(_pv_save_lines)
            full_code = _pv_init_code + "\n" + full_code + _pv_save_code

        # Step 5: Call _scope_exec with the combined code
        # (_scope_outputs, _scope_stdout, _scope_error) = _scope_exec(
        #     code, _inputs, output_names, results, _callbacks, skip_map, cache,
        #     node_id=node_id, dynamic_inputs=...
        # )
        # Check if any inputs should be dynamically resolved from results
        # (used when upstream is a collector node with autoRun=False)
        _scope_kwargs = [
            ast.keyword(
                arg="node_id",
                value=ast.Constant(node_id),
            ),
            ast.keyword(
                arg="persistent_locals",
                value=ast.Constant(persistent_locals),
            ),
        ]
        _dynamic_inputs = config.get("_dynamic_inputs")
        if _dynamic_inputs:
            _scope_kwargs.append(
                ast.keyword(
                    arg="dynamic_inputs",
                    value=ast.Constant(_dynamic_inputs),
                ),
            )
        stmts.append(
            ast.Assign(
                targets=[
                    ast.Tuple(
                        elts=[
                            ast.Name(id="_scope_outputs", ctx=ast.Store()),
                            ast.Name(id="_scope_stdout", ctx=ast.Store()),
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
                    keywords=_scope_kwargs,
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
                    ast.Name(id="_scope_stdout", ctx=ast.Load()),
                    ast.Name(id="_scope_outputs", ctx=ast.Load()),
                ],
            ),
            error_expr=ast.Name(id="_scope_error", ctx=ast.Load()),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts
