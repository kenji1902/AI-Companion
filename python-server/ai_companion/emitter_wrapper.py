"""
Emitter wrapper utility — encapsulates the skip check, cache check, 
on_node_start callback, and emitter invocation into a single AST function.

This eliminates duplication between the parent plan and branch functions
in compiler.py. Adding a new node type only requires creating an emitter;
no changes to the compiler's skip/cache/callback scaffolding needed.
"""

import ast
from .emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)


def wrap_node_execution(node_id: str, node_type: str, node: dict,
                        input_schemas: list, config: dict,
                        emitter,
                        function_handles=None, node_map=None,
                        fn_schemas_map=None, async_output_map=None,
                        function_handle_map=None,
                        regular_schemas_map=None,
                        voice_config=None,
                        skip_cache=False) -> list:
    """
    Build AST statements for executing a single node, including:
      - Cache check (if already in results, skip execution — omitted when skip_cache=True)
      - on_node_start callback
      - Emitter code (resolves inputs, runs node logic)
      - Store result + on_node_result callback
    
    If function_handles is provided, passes it to the emitter so it can
    emit inline upstream function node execution code.
    
    NOTE: Skip check is NOT included here. Callers should add their own
    skip check (with return/continue as appropriate) before calling this.
    
    Args:
        node_id: The node's ID string
        node_type: The type string (e.g., 'transformNode')
        node: The full node dict
        input_schemas: Input resolution schemas
        config: Node config dict
        emitter: The emitter instance (must have .emit() method)
        function_handles: Optional list of (source_id, fn_name, is_async)
        node_map: Optional node map for resolving function deps
        fn_schemas_map: Optional schemas map for function deps
        async_output_map: Optional map of async source nodes
        function_handle_map: Optional map of node -> fn-handles (for recursive resolution)
        regular_schemas_map: Optional map of regular schemas
        voice_config: Optional dict with TTS config for voice-enabled nodes
        skip_cache: When True, omit the cache check (for scope-inner nodes
                     that need to re-execute on each loop iteration)
    
    Returns:
        list[ast.stmt]: Complete AST for executing this node
    """
    stmts = []

    # on_node_start callback: only fire if node_id not already in results (dedup)
    on_start_call = ast.If(
        test=ast.BoolOp(
            op=ast.And(),
            values=[
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("on_node_start")],
                    keywords=[],
                ),
                ast.UnaryOp(
                    op=ast.Not(),
                    operand=ast.Compare(
                        left=ast.Constant(node_id),
                        ops=[ast.In()],
                        comparators=[ast.Name(id="results", ctx=ast.Load())],
                    ),
                ),
            ],
        ),
        body=[
            ast.Expr(
                value=ast.Call(
                    func=ast.Subscript(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        slice=ast.Constant("on_node_start"),
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant(node_id)],
                    keywords=[],
                )
            )
        ],
        orelse=[],
    )

    if skip_cache:
        # No cache check — execute every time (for scope-inner loop re-execution)
        exec_body = [on_start_call]
        if emitter:
            emit_kwargs = {}
            if function_handles is not None:
                emit_kwargs['function_handles'] = function_handles
            if node_map is not None:
                emit_kwargs['node_map'] = node_map
            if fn_schemas_map is not None:
                emit_kwargs['fn_schemas_map'] = fn_schemas_map
            if async_output_map is not None:
                emit_kwargs['async_output_map'] = async_output_map
            if function_handle_map is not None:
                emit_kwargs['function_handle_map'] = function_handle_map
            if regular_schemas_map is not None:
                emit_kwargs['regular_schemas_map'] = regular_schemas_map
            if voice_config is not None:
                emit_kwargs['voice_config'] = voice_config
            exec_body.extend(emitter.emit(node_id, node, input_schemas, config, **emit_kwargs))
        else:
            exec_body.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="results", ctx=ast.Store()),
                            slice=ast.Constant(node_id),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Dict(
                        keys=[ast.Constant("error")],
                        values=[ast.Constant(f"Unknown type: {node_type}")],
                    ),
                )
            )
        stmts.extend(exec_body)
    else:
        # Cache check: if node_id already in results (from cache), skip execution
        cache_check = ast.If(
            test=ast.Compare(
                left=ast.Constant(node_id),
                ops=[ast.In()],
                comparators=[ast.Name(id="results", ctx=ast.Load())],
            ),
            body=[ast.Pass()],
            orelse=[],
        )

        # Emitter logic goes in the else branch of cache check
        if emitter:
            # Build emit kwargs, passing voice_config if available
            emit_kwargs = {}
            if function_handles is not None:
                emit_kwargs['function_handles'] = function_handles
            if node_map is not None:
                emit_kwargs['node_map'] = node_map
            if fn_schemas_map is not None:
                emit_kwargs['fn_schemas_map'] = fn_schemas_map
            if async_output_map is not None:
                emit_kwargs['async_output_map'] = async_output_map
            if function_handle_map is not None:
                emit_kwargs['function_handle_map'] = function_handle_map
            if regular_schemas_map is not None:
                emit_kwargs['regular_schemas_map'] = regular_schemas_map
            if voice_config is not None:
                emit_kwargs['voice_config'] = voice_config

            emitted = emitter.emit(node_id, node, input_schemas, config, **emit_kwargs)
            cache_check.orelse = [on_start_call] + emitted
        else:
            cache_check.orelse = [
                on_start_call,
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="results", ctx=ast.Store()),
                            slice=ast.Constant(node_id),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Dict(
                        keys=[ast.Constant("error")],
                        values=[ast.Constant(f"Unknown type: {node_type}")],
                    ),
                ),
            ]

        stmts.append(cache_check)

    return stmts


def build_skip_return_block(node_id: str, node_type: str, node: dict) -> list:
    """
    Build a skip block that stores a skipped result and returns None.
    Used in branch functions where return is appropriate instead of continue.
    
    Returns:
        list[ast.stmt]: [skip_if_check, ...]
    """
    return [
        ast.Assign(
            targets=[
                ast.Subscript(
                    value=ast.Name(id="results", ctx=ast.Store()),
                    slice=ast.Constant(node_id),
                    ctx=ast.Store(),
                )
            ],
            value=ast.Dict(
                keys=[
                    ast.Constant("node_id"),
                    ast.Constant("node_type"),
                    ast.Constant("node_label"),
                    ast.Constant("outputs"),
                    ast.Constant("execution_log"),
                    ast.Constant("error"),
                    ast.Constant("_skipped"),
                ],
                values=[
                    ast.Constant(node_id),
                    ast.Constant(node_type),
                    ast.Constant(node.get("data", {}).get("label", node_type)),
                    ast.Dict(keys=[], values=[]),
                    ast.Dict(keys=[], values=[]),
                    ast.Constant(None),
                    ast.Constant(True),
                ],
            ),
        ),
        ast.Return(value=ast.Constant(None)),
    ]
