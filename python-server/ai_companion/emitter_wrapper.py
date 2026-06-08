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
                        emitter) -> list:
    """
    Build AST statements for executing a single node, including:
      - Cache check (if already in results, skip execution)
      - on_node_start callback
      - Emitter code (resolves inputs, runs node logic)
      - Store result + on_node_result callback
    
    NOTE: Skip check is NOT included here. Callers should add their own
    skip check (with return/continue as appropriate) before calling this.
    
    Args:
        node_id: The node's ID string
        node_type: The type string (e.g., 'transformNode')
        node: The full node dict
        input_schemas: Input resolution schemas
        config: Node config dict
        emitter: The emitter instance (must have .emit() method)
    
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
        emitted = emitter.emit(node_id, node, input_schemas, config)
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
