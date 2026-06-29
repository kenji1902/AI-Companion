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
from ..emitters.context import EmitContext


def wrap_node_execution(node_id: str, node_type: str, node: dict,
                        input_schemas: list, config: dict,
                        emitter,
                        function_handles=None, node_map=None,
                        fn_schemas_map=None, async_output_map=None,
                        function_handle_map=None,
                        regular_schemas_map=None,
                        voice_config=None,
                        skip_cache=False,
                        retry_count=0, retry_delay=1000) -> list:
    """
    Build AST statements for executing a single node, including:
      - Cache check (if already in results, skip execution — omitted when skip_cache=True)
      - on_node_start callback
      - Emitter code (resolves inputs, runs node logic)
      - Store result + on_node_result callback
      - Retry logic (if retry_count > 0, wraps emitter in retry loop)
    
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
        retry_count: Number of retries on failure (default 0 = no retries)
        retry_delay: Delay between retries in ms (default 1000)
    
    Returns:
        list[ast.stmt]: Complete AST for executing this node
    """
    stmts = []

    # Execution timing: record start time
    # _start_time = time.time()
    start_time_assign = ast.Assign(
        targets=[ast.Name(id="_start_time", ctx=ast.Store())],
        value=ast.Call(
            func=ast.Attribute(
                value=ast.Name(id="time", ctx=ast.Load()),
                attr="time",
                ctx=ast.Load(),
            ),
            args=[],
            keywords=[],
        ),
    )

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

    # Helper: build execution timing assignment
    # _execution_ms = round((time.time() - _start_time) * 1000)
    exec_timing_assign = ast.Assign(
        targets=[
            ast.Subscript(
                value=ast.Subscript(
                    value=ast.Name(id="results", ctx=ast.Load()),
                    slice=ast.Constant(node_id),
                    ctx=ast.Load(),
                ),
                slice=ast.Constant("_execution_ms"),
                ctx=ast.Store(),
            )
        ],
        value=ast.Call(
            func=ast.Name(id="round", ctx=ast.Load()),
            args=[
                ast.BinOp(
                    left=ast.BinOp(
                        left=ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="time", ctx=ast.Load()),
                                attr="time",
                                ctx=ast.Load(),
                            ),
                            args=[],
                            keywords=[],
                        ),
                        op=ast.Sub(),
                        right=ast.Name(id="_start_time", ctx=ast.Load()),
                    ),
                    op=ast.Mult(),
                    right=ast.Constant(1000),
                ),
            ],
            keywords=[],
        ),
    )

    if skip_cache:
        # No cache check — execute every time (for scope-inner loop re-execution)
        exec_body = [start_time_assign, on_start_call]
        if emitter:
            ctx = EmitContext(
                node_id=node_id, node=node, inputs_schema=input_schemas,
                config=config, node_map=node_map,
                function_handles=function_handles,
                fn_schemas_map=fn_schemas_map,
                async_output_map=async_output_map,
                function_handle_map=function_handle_map,
                regular_schemas_map=regular_schemas_map,
                voice_config=voice_config,
                retry_count=retry_count, retry_delay=retry_delay,
                skip_cache=True,
            )
            exec_body.extend(emitter.emit(ctx))
            exec_body.append(exec_timing_assign)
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
            _emit_ctx = EmitContext(
                node_id=node_id, node=node, inputs_schema=input_schemas,
                config=config, node_map=node_map,
                function_handles=function_handles,
                fn_schemas_map=fn_schemas_map,
                async_output_map=async_output_map,
                function_handle_map=function_handle_map,
                regular_schemas_map=regular_schemas_map,
                voice_config=voice_config,
                retry_count=retry_count, retry_delay=retry_delay,
            )
            emitted = emitter.emit(_emit_ctx)

            # Wrap in retry loop if retry_count > 0
            if retry_count > 0:
                # Build: for _attempt in range(1 + retry_count):
                #   try: ...emitted... ; break
                #   except Exception as _e:
                #     if _attempt == retry_count: raise
                #     _on_retry callback if available
                #     time.sleep(retry_delay / 1000)
                retry_body = []
                # try body: emitted + break
                try_body_retry = list(emitted) + [
                    ast.Break()
                ]
                # except Exception as _e:
                except_handler = ast.ExceptHandler(
                    type=ast.Name(id="Exception", ctx=ast.Load()),
                    name="_e",
                    body=[
                        # if _attempt == retry_count: raise
                        ast.If(
                            test=ast.Compare(
                                left=ast.Name(id="_attempt", ctx=ast.Load()),
                                ops=[ast.Eq()],
                                comparators=[ast.Constant(retry_count)],
                            ),
                            body=[ast.Raise(exc=ast.Name(id="_e", ctx=ast.Load()), cause=None)],
                            orelse=[
                                # on_node_retry callback
                                ast.If(
                                    test=ast.Call(
                                        func=ast.Attribute(
                                            value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                            attr="get",
                                            ctx=ast.Load(),
                                        ),
                                        args=[ast.Constant("on_node_retry")],
                                        keywords=[],
                                    ),
                                    body=[
                                        ast.Expr(
                                            value=ast.Call(
                                                func=ast.Subscript(
                                                    value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                                    slice=ast.Constant("on_node_retry"),
                                                    ctx=ast.Load(),
                                                ),
                                                args=[
                                                    ast.Constant(node_id),
                                                    ast.Name(id="_attempt", ctx=ast.Load()),
                                                    ast.Constant(retry_count),
                                                ],
                                                keywords=[],
                                            ),
                                        ),
                                    ],
                                    orelse=[],
                                ),
                                # time.sleep(retry_delay / 1000)
                                ast.Expr(
                                    value=ast.Call(
                                        func=ast.Attribute(
                                            value=ast.Name(id="time", ctx=ast.Load()),
                                            attr="sleep",
                                            ctx=ast.Load(),
                                        ),
                                        args=[
                                            ast.BinOp(
                                                left=ast.Constant(retry_delay),
                                                op=ast.Div(),
                                                right=ast.Constant(1000),
                                            )
                                        ],
                                        keywords=[],
                                    ),
                                ),
                            ],
                        ),
                    ],
                )
                retry_body.append(
                    ast.Try(
                        body=try_body_retry,
                        handlers=[except_handler],
                        orelse=[],
                        finalbody=[],
                    )
                )
                retry_loop = ast.For(
                    target=ast.Name(id="_attempt", ctx=ast.Store()),
                    iter=ast.Call(
                        func=ast.Name(id="range", ctx=ast.Load()),
                        args=[ast.Constant(1 + retry_count)],
                        keywords=[],
                    ),
                    body=retry_body,
                    orelse=[],
                )
                cache_check.orelse = [start_time_assign, on_start_call, retry_loop, exec_timing_assign]
            else:
                cache_check.orelse = [start_time_assign, on_start_call] + emitted + [exec_timing_assign]
        else:
            cache_check.orelse = [
                start_time_assign,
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
