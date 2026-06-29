"""Shared AST-building utilities for emitting inline fn-dependency execution.

Both TransformEmitter and LlmEmitter use this module to emit code that
executes upstream function nodes on-demand when they have fn-handle connections.

Supports recursive fn-handle resolution (function node itself has fn-handles)
and LLM nodes as fn-dependency sources.

The key pattern emitted:
    if source_id not in results:
        _inputs = {}  (resolve source's own inputs, including recursive fn-handles)
        ... execute source node inline (transform or LLM) ...
        results[source_id] = {...}
    _fn_result = results[source_id]["outputs"]
    if is_async and _fn_result is a Future:
        _inputs[fn_name] = _resolve_async_output(...)
    else:
        _inputs[fn_name] = _fn_result.get("output") or _fn_result.get("result")
"""

import ast
from .emitter_utils import resolve_inputs_stmts, make_result_dict, store_result
from .exceptions import CircularDependencyError


FN_PREFIX = "fn-"
ASYNC_OUTPUT_HANDLE = "output-async"


def emit_fn_dependency_block(source_id, fn_name, is_async,
                              node_map, fn_schemas_map, async_output_map,
                              function_handle_map=None,
                              _resolving_chain=None):
    """Emit AST statements for on-demand execution of a function dependency.

    The emitted code:
    1. Checks if source_id not in results
    2. If not, resolves source's own inputs (including recursive fn-handles)
       by calling itself recursively for each of the source's fn-handles
    3. Executes source node via its emitter (_transform_exec for transform,
       _run_llm for LLM, etc.)
    4. Stores result in results[source_id]
    5. Fires on_node_start and on_node_result callbacks so the UI shows
       the fn-handle source node in execution results
    6. Extracts the output value and stores it in _inputs[fn_name]
    7. If is_async, wraps the extraction with _resolve_async_output
    
    Args:
        source_id: ID of the upstream function node to execute
        fn_name: The name under which to store the result in _inputs
        is_async: Whether the source node has async output (Future)
        node_map: dict of all node entries
        fn_schemas_map: schemas map (fn-handles removed) for input resolution
        async_output_map: map of node_id -> True if node has async output
        function_handle_map: map of node_id -> [(src_id, fn_name, is_async)]
            Used for recursive fn-handle resolution
        _resolving_chain: Internal — set of node IDs currently being resolved
                          in this recursive chain, used for cycle detection.

    Returns:
        list[ast.stmt]: The AST statements

    Raises:
        CircularDependencyError: If a circular fn-handle dependency is detected.
    """
    from ..emitters import get_emitter
    
    # ── Cycle detection ──
    if _resolving_chain is None:
        _resolving_chain = set()
    if source_id in _resolving_chain:
        chain_desc = " → ".join(list(_resolving_chain) + [source_id])
        raise CircularDependencyError(
            f"Circular fn-handle dependency detected: {chain_desc}"
        )
    _resolving_chain = _resolving_chain | {source_id}
    
    entry = node_map.get(source_id)
    if not entry:
        return []
    
    source_node = entry["node"]
    source_type = source_node.get("type")
    source_config = source_node.get("config", {})
    source_label = source_node.get("data", {}).get("label", source_type)
    source_regular_schemas = fn_schemas_map.get(source_id, [])
    source_async = source_config.get("asyncMode", False)
    source_fn_handles = (function_handle_map or {}).get(source_id, [])

    stmts = []
    safe_id = source_id.replace("-", "_")
    fn_result_var = f"_fn_result_{safe_id}"
    fn_inputs_var = f"_fn_inputs_{safe_id}"
    
    # Build the "if not in results" body
    exec_body = []

    # Save consumer's _inputs, then let resolve_inputs_stmts create fresh _inputs
    # so we don't overwrite the consumer's fn-handle values already in _inputs
    # fn_inputs_var = _inputs 
    exec_body.append(
        ast.Assign(
            targets=[ast.Name(id=fn_inputs_var, ctx=ast.Store())],
            value=ast.Name(id="_inputs", ctx=ast.Load()),
        )
    )

    # Step A: Resolve source's own regular inputs (non-fn handles) into _inputs
    exec_body.extend(resolve_inputs_stmts(source_id, source_regular_schemas))

    # Step B: Recursively resolve source's own fn-handles
    for sub_source_id, sub_fn_name, sub_is_async in source_fn_handles:
        sub_stmts = emit_fn_dependency_block(
            sub_source_id, sub_fn_name, sub_is_async,
            node_map, fn_schemas_map, async_output_map,
            function_handle_map=function_handle_map,
            _resolving_chain=_resolving_chain,
        )
        exec_body.extend(sub_stmts)

    # Step C: Apply defaults for source's variable inputs
    source_var_defs = source_config.get("inputs", {})
    for varname, vardef in source_var_defs.items():
        default_val = vardef.get("default", "")
        exec_body.append(
            # if varname not in _inputs:
            #   _inputs[varname] = default_val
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
                                value=ast.Name(id="_inputs", ctx=ast.Store()),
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

    # Step D: Execute source node code
    # Use emitter for the source node type, fallback to _transform_exec
    source_emitter = get_emitter(source_type) if source_type != "transformNode" else None

    if source_emitter:
        # For non-transform nodes (LLM, etc.), use emitter to produce execution code.
        # The emitter does its own input resolution, so we pass the regular schemas
        # (already resolved above) as input_schemas to avoid double-resolution.
        # However, the emitter expects to do its own resolve_inputs_stmts, so we
        # must NOT pass our already-resolved _inputs. Instead, let the emitter
        # handle everything from scratch by calling emitter.emit().
        # But we already resolved source's fn-handles into _inputs... so we
        # need a special approach: we use the emitter but skip its input resolution.
        pass

    # For all node types, use the standard execution approach:
    # transformNode -> _transform_exec / _async_transform_exec
    # Other types -> their emitter
    if source_type == "transformNode":
        source_code = source_config.get("code", "")
        source_output_defs = source_config.get("outputs", {})

        # Build the on_stdout lambda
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
                    args=[ast.Constant(source_id),
                          ast.Name(id="line", ctx=ast.Load())],
                    keywords=[],
                ),
            ),
            orelse=ast.Constant(None),
        )

        source_output_defs_dict = None
        if source_output_defs:
            source_output_defs_dict = ast.Dict(
                keys=[ast.Constant(k) for k in source_output_defs],
                values=[ast.Dict(
                    keys=[ast.Constant("type")],
                    values=[ast.Constant(v.get("type", "string"))],
                ) for v in source_output_defs.values()],
            )

        exec_func = "_async_transform_exec" if source_async else "_transform_exec"
        if source_async:
            # Async mode: store the Future directly without unpacking
            exec_body.append(
                ast.Assign(
                    targets=[ast.Name(id="_fn_future", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Name(id=exec_func, ctx=ast.Load()),
                        args=[
                            ast.Constant(source_code),
                            ast.Name(id="_inputs", ctx=ast.Load()),
                            source_output_defs_dict or ast.Constant(None),
                            _on_stdout_var,
                        ],
                        keywords=[],
                    ),
                )
            )
        else:
            exec_body.append(
                ast.Assign(
                    targets=[
                        ast.Tuple(
                            elts=[
                                ast.Name(id="_fn_outputs", ctx=ast.Store()),
                                ast.Name(id="_fn_stdout", ctx=ast.Store()),
                                ast.Name(id="_fn_error", ctx=ast.Store()),
                            ],
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Call(
                        func=ast.Name(id=exec_func, ctx=ast.Load()),
                        args=[
                            ast.Constant(source_code),
                            ast.Name(id="_inputs", ctx=ast.Load()),
                            source_output_defs_dict or ast.Constant(None),
                            _on_stdout_var,
                        ],
                        keywords=[],
                    ),
                )
            )
    elif source_emitter:
        # Non-transform node: use its emitter with EmitContext
        from ..emitters.context import EmitContext
        _fn_emit_ctx = EmitContext(
            node_id=source_id, node=source_node,
            inputs_schema=source_regular_schemas,
            config=source_config, node_map=node_map,
            fn_schemas_map=fn_schemas_map,
            async_output_map=async_output_map,
            function_handle_map=function_handle_map,
        )
        emitted_source = source_emitter.emit(_fn_emit_ctx)
        exec_body.extend(emitted_source)
    else:
        # Unknown node type: skip gracefully
        exec_body.append(
            ast.Assign(
                targets=[
                    ast.Tuple(
                        elts=[
                            ast.Name(id="_fn_outputs", ctx=ast.Store()),
                            ast.Name(id="_fn_stdout", ctx=ast.Store()),
                            ast.Name(id="_fn_error", ctx=ast.Store()),
                        ],
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Tuple(
                    elts=[
                        ast.Dict(keys=[], values=[]),
                        ast.Constant(""),
                        ast.Constant(None),
                    ],
                    ctx=ast.Load(),
                ),
            )
        )

    # Store result for the function node
    # For emitter-produced code, the emitter already stores results,
    # so we only store if using transform exec path
    if source_type == "transformNode" or not source_emitter:
        if source_async:
            outputs_var = ast.Name(id="_fn_future", ctx=ast.Load())
            log_stdout = ast.Constant("")
            log_result = ast.Constant(None)
            error_var = ast.Constant(None)
        else:
            outputs_var = ast.Name(id="_fn_outputs", ctx=ast.Load())
            log_stdout = ast.Name(id="_fn_stdout", ctx=ast.Load())
            log_result = ast.Name(id="_fn_outputs", ctx=ast.Load())
            error_var = ast.Name(id="_fn_error", ctx=ast.Load())
        
        fn_result_dict = make_result_dict(
            source_id, source_type, source_label,
            outputs_expr=outputs_var,
            log_expr=ast.Dict(
                keys=[ast.Constant("code"), ast.Constant("stdout"),
                      ast.Constant("result")],
                values=[
                    ast.Constant(source_config.get("code", "")),
                    log_stdout,
                    log_result,
                ],
            ),
            error_expr=error_var,
        )
        exec_body.append(store_result(source_id, fn_result_dict))

        # Fire on_node_start callback so the UI shows this fn-handle node
        exec_body.append(
            ast.If(
                test=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("on_node_start")],
                    keywords=[],
                ),
                body=[
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Subscript(
                                value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                slice=ast.Constant("on_node_start"),
                                ctx=ast.Load(),
                            ),
                            args=[ast.Constant(source_id)],
                            keywords=[],
                        )
                    )
                ],
                orelse=[],
            )
        )

        # Fire on_node_result callback so the UI shows this fn-handle node's result
        exec_body.append(
            ast.If(
                test=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("on_node_result")],
                    keywords=[],
                ),
                body=[
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Subscript(
                                value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                slice=ast.Constant("on_node_result"),
                                ctx=ast.Load(),
                            ),
                            args=[ast.Subscript(
                                value=ast.Name(id="results", ctx=ast.Load()),
                                slice=ast.Constant(source_id),
                                ctx=ast.Load(),
                            )],
                            keywords=[],
                        )
                    )
                ],
                orelse=[],
            )
                )

    # Restore consumer's _inputs after source execution
    exec_body.append(
        ast.Assign(
            targets=[ast.Name(id="_inputs", ctx=ast.Store())],
            value=ast.Name(id=fn_inputs_var, ctx=ast.Load()),
        )
    )

    # Wrap in "if source_id not in results"
    stmts.append(
        ast.If(
            test=ast.Compare(
                left=ast.Constant(source_id),
                ops=[ast.NotIn()],
                comparators=[ast.Name(id="results", ctx=ast.Load())],
            ),
            body=exec_body,
            orelse=[],
        )
    )
    
    # Extract the output and store in _inputs[fn_name]
    stmts.append(
        ast.Assign(
            targets=[ast.Name(id=fn_result_var, ctx=ast.Store())],
            value=ast.Subscript(
                value=ast.Subscript(
                    value=ast.Name(id="results", ctx=ast.Load()),
                    slice=ast.Constant(source_id),
                    ctx=ast.Load(),
                ),
                slice=ast.Constant("outputs"),
                ctx=ast.Load(),
            ),
        )
    )
    
    if is_async:
        resolve_fn = ("_resolve_async_llm_output"
                      if source_type == "llmNode"
                      else "_resolve_async_output")
        # Resolve Future to dict, then unwrap from dict to raw value
        stmts.append(
            ast.Assign(
                targets=[
                    ast.Subscript(
                        value=ast.Name(id="_inputs", ctx=ast.Store()),
                        slice=ast.Constant(fn_name),
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Call(
                    func=ast.Name(id="_get_fn_value", ctx=ast.Load()),
                    args=[ast.Call(
                        func=ast.Name(id=resolve_fn, ctx=ast.Load()),
                        args=[ast.Name(id=fn_result_var, ctx=ast.Load())],
                        keywords=[],
                    )],
                    keywords=[],
                ),
            )
        )
    else:
        # Sync: extract the raw value from the outputs dict.
        # For standard nodes (LLM, output): outputs = {"output": value, "result": value}
        # For transform with dynamic outputs: outputs = {"out-out1": value, ...}
        # Single-value outputs are returned directly so fn1 = <value>, not fn1 = {'out-out1': <value>}.
        stmts.append(
            ast.Assign(
                targets=[
                    ast.Subscript(
                        value=ast.Name(id="_inputs", ctx=ast.Store()),
                        slice=ast.Constant(fn_name),
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Call(
                    func=ast.Name(id="_get_fn_value", ctx=ast.Load()),
                    args=[ast.Name(id=fn_result_var, ctx=ast.Load())],
                    keywords=[],
                ),
            )
        )

    
    
    return stmts
