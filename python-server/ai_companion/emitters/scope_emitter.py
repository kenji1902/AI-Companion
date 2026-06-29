"""
Scope node emitter.
Emits AST statements that execute the scope's user code with {{Node_Blocks}}
replaced by the inner subgraph's emitted Python code — using AST-based
substitution with graceful string fallback.

The scope's code runs via exec() through a _scope_exec helper that:
- Injects resolved inputs as local variables
- Provides results, _callbacks, skip_map, cache to the exec frame
- Collects output variables after execution
"""

import ast
from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, subsc_store, dict_lit, if_not_in, compare,
    if_stmt, name, constant, list_lit,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    store_result,
    on_node_result_call,
)


SCOPE_BLOCK_PLACEHOLDER = "{{Node_Blocks}}"
_AST_PLACEHOLDER = "__INNER_NODE_BLOCKS__"


def _build_combined_code(user_code: str, inner_code_str: str,
                          output_names: list, persistent_vars: list,
                          node_id: str) -> str:
    """
    Build the combined scope code using AST-based substitution.
    
    Strategy:
    1. Replace {{Node_Blocks}} with __INNER_NODE_BLOCKS__ (valid Python name)
    2. Parse with ast.parse()
    3. Walk AST via NodeTransformer to find ast.Name(id='__INNER_NODE_BLOCKS__')
    4. Replace with parsed inner subgraph code (properly indented)
    5. Unparse back to string
    6. Fall back to string substitution on parse failure
    """
    if SCOPE_BLOCK_PLACEHOLDER not in user_code:
        return user_code

    # Try AST-based substitution first
    try:
        modified_code = user_code.replace(SCOPE_BLOCK_PLACEHOLDER, _AST_PLACEHOLDER)
        tree = ast.parse(modified_code)

        class PlaceholderReplacer(ast.NodeTransformer):
            def visit_Expr(self, node):
                # Check if this Expr node wraps the placeholder Name
                if isinstance(node.value, ast.Name) and node.value.id == _AST_PLACEHOLDER:
                    indent = " " * node.col_offset if node.col_offset else ""
                    indented = "\n".join(
                        (indent + line) if line.strip() else line
                        for line in inner_code_str.split("\n")
                    ) if inner_code_str else ""
                    # Live result reporting
                    live_extra = ""
                    if output_names:
                        out_items = ", ".join(
                            f'"{n}": {n}' for n in output_names
                        )
                        live_extra = (
                            f"\n{indent}"
                            f"results['{node_id}'] = {{"
                            f"'node_id': '{node_id}', "
                            f"'node_type': 'scopeNode', "
                            f"'outputs': {{{out_items}}}}}"
                            f"\n{indent}"
                            f"_callbacks.get('on_node_result', lambda _: None)"
                            f"(results['{node_id}'])"
                        )
                    # Persistent var save code
                    pv_extra = ""
                    if persistent_vars:
                        pv_lines = ["# Auto: save persistent state"]
                        for pv in persistent_vars:
                            pv_name = pv.get("name", "")
                            if pv_name:
                                pv_lines.append(
                                    f"_scope_state['{pv_name}'] = {pv_name}"
                                )
                        pv_extra = "\n" + "\n".join(
                            (indent + line) if line.strip() else line
                            for line in pv_lines
                        )
                    injected = indented + live_extra + pv_extra
                    injected_ast = ast.parse(injected)
                    # Return the list of statements (NodeTransformer spreads
                    # lists returned from visit_Expr into the parent body).
                    return injected_ast.body
                return self.generic_visit(node)

        replacer = PlaceholderReplacer()
        new_tree = replacer.visit(tree)
        ast.fix_missing_locations(new_tree)
        return ast.unparse(new_tree)
    except SyntaxError:
        # Fall through to string substitution
        pass

    # ── String substitution fallback ──
    lines = user_code.split("\n")
    target_line_idx = -1
    for i in range(len(lines) - 1, -1, -1):
        stripped = lines[i].strip()
        if SCOPE_BLOCK_PLACEHOLDER in stripped and not stripped.startswith("#"):
            target_line_idx = i
            break

    if target_line_idx >= 0:
        target_line = lines[target_line_idx]
        indent = target_line[:len(target_line) - len(target_line.lstrip())]
        indented_inner = ""
        if indent and inner_code_str:
            indented_inner = "\n".join(
                (indent + line) if line.strip() else line
                for line in inner_code_str.split("\n")
            )
        else:
            indented_inner = inner_code_str
        before, after = user_code.rsplit(SCOPE_BLOCK_PLACEHOLDER, 1)
        _live_report_lines = []
        if output_names:
            _out_items = ", ".join(
                f"\"out-{n}\": {n}" for n in output_names
            )
            _live_report_lines.append(
                f"results['{node_id}'] = {{'node_id': '{node_id}', "
                f"'node_type': 'scopeNode', 'outputs': {{{_out_items}}}}}"
            )
            _live_report_lines.append(
                f"_callbacks.get('on_node_result', lambda _: None)"
                f"(results['{node_id}'])"
            )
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
        full_code = user_code
    return full_code


class ScopeEmitter(BaseEmitter):
    node_type = "scopeNode"

    def emit(self, ctx: EmitContext) -> list:
        user_code = ctx.config.get("code", "")
        var_defs = ctx.config.get("inputs", {})
        output_defs = ctx.config.get("outputs", {})
        node_label = ctx.node.get("data", {}).get("label", "Scope")
        persistent_locals = ctx.config.get("persistentLocals", False)
        persistent_vars = ctx.config.get("persistentVars", [])

        # The compiler injects the inner subgraph's emitted code into config
        inner_code_str = ctx.config.get("_inner_code", "")

        stmts = []

        # Step 1: Resolve regular inputs (upstream connections) into _inputs dict
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # Step 2: Apply defaults for variable inputs
        for varname, vardef in var_defs.items():
            default_val = vardef.get("default", "")
            stmts.append(if_stmt(
                compare(constant(varname), "not in", [name("_inputs")]),
                [assign(
                    [subsc_store(name("_inputs"), constant(varname))],
                    constant(default_val),
                )],
            ))

        # Extract output variable names (needed before Step 3 for live reporting)
        output_names = list(output_defs.keys()) if output_defs else []

        # Step 3: Build the combined code with AST-based substitution (fallback to string)
        full_code = _build_combined_code(
            user_code, inner_code_str, output_names,
            persistent_vars, ctx.node_id,
        )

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
        _dynamic_inputs = ctx.config.get("_dynamic_inputs")
        _scope_kwargs = {
            "node_id": constant(ctx.node_id),
            "persistent_locals": constant(persistent_locals),
        }
        if _dynamic_inputs:
            _scope_kwargs["dynamic_inputs"] = constant(_dynamic_inputs)
        stmts.append(assign(
            ["_scope_outputs", "_scope_stdout", "_scope_error"],
            call("_scope_exec",
                 constant(full_code), name("_inputs"),
                 list_lit([constant(n) for n in output_names]),
                 name("results"), name("_callbacks"),
                 name("skip_map"), name("cache"),
                 **_scope_kwargs),
            unpack=True,
        ))

        # Step 6: Store result
        result_dict = dict_lit({
            "node_id": ctx.node_id,
            "node_type": "scopeNode",
            "node_label": node_label,
            "outputs": name("_scope_outputs"),
            "execution_log": dict_lit({
                "code": full_code,
                "stdout": name("_scope_stdout"),
                "result": name("_scope_outputs"),
            }),
            "error": name("_scope_error"),
        })
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        return stmts
