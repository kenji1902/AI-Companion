"""
Shared utility functions for node emitters.
Contains AST-building helpers for wiring inputs, escaping code, etc.
"""

import ast

VAR_PREFIX = "var-"


def resolve_inputs_stmts(node_id: str, inputs_schema: list) -> list:
    """
    Build AST statements that resolve inputs from results[] into a local _inputs dict.

    Returns list[ast.stmt] that populates:
        _inputs = {}
        _inputs["key"] = results["src_id"]["outputs"].get("src_key")

    Handles the fallback logic:
    - For join branch fallbacks (is_fallback=True), only set if key not already present.
    - Uses .get() to safely handle missing keys.
    """
    stmts = []
    empty_dict = ast.Dict(keys=[], values=[])
    stmts.append(
        ast.Assign(
            targets=[ast.Name(id="_inputs", ctx=ast.Store())],
            value=empty_dict,
        )
    )

    for source_id, source_key, target_key, is_fallback in inputs_schema:
        target_key_const = ast.Constant(target_key)

        if source_key is not None:
            # results.get("src_id", {}).get("outputs", {}).get("src_key")
            # Uses .get() at every level so missing upstream nodes don't crash
            empty_dict = ast.Dict(keys=[], values=[])
            source_expr = ast.Call(
                func=ast.Attribute(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="results", ctx=ast.Load()),
                                    attr="get",
                                    ctx=ast.Load(),
                                ),
                                args=[ast.Constant(source_id), empty_dict],
                                keywords=[],
                            ),
                            attr="get",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Constant("outputs"), empty_dict],
                        keywords=[],
                    ),
                    attr="get",
                    ctx=ast.Load(),
                ),
                args=[ast.Constant(source_key)],
                keywords=[],
            )
        else:
            # Entire outputs dict as fallback — safe .get() chain
            empty_dict = ast.Dict(keys=[], values=[])
            source_expr = ast.Call(
                func=ast.Attribute(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="results", ctx=ast.Load()),
                            attr="get",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Constant(source_id), empty_dict],
                        keywords=[],
                    ),
                    attr="get",
                    ctx=ast.Load(),
                ),
                args=[ast.Constant("outputs")],
                keywords=[],
            )

        if is_fallback:
            # if "target_key" not in _inputs: _inputs["target_key"] = source_expr
            stmts.append(
                ast.If(
                    test=ast.Compare(
                        left=ast.Constant(target_key),
                        ops=[ast.NotIn()],
                        comparators=[ast.Name(id="_inputs", ctx=ast.Load())],
                    ),
                    body=[
                        ast.Assign(
                            targets=[
                                ast.Subscript(
                                    value=ast.Name(id="_inputs", ctx=ast.Load()),
                                    slice=target_key_const,
                                    ctx=ast.Store(),
                                )
                            ],
                            value=source_expr,
                        )
                    ],
                    orelse=[],
                )
            )
        else:
            # _inputs["key"] = results["src"]["outputs"].get("src_key")
            stmts.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="_inputs", ctx=ast.Load()),
                            slice=target_key_const,
                            ctx=ast.Store(),
                        )
                    ],
                    value=source_expr,
                )
            )

            # Fallback: if _inputs["key"] is None, try source["result"] (for "output" keys)
            # Only add fallback if the source_key is "output" (meaning no specific handle was wired)
            if source_key == "output":
                # results.get("src_id", {}).get("outputs", {}).get("result")
                empty_dict = ast.Dict(keys=[], values=[])
                fallback_val = ast.Call(
                    func=ast.Attribute(
                        value=ast.Call(
                            func=ast.Attribute(
                                value=ast.Call(
                                    func=ast.Attribute(
                                        value=ast.Name(id="results", ctx=ast.Load()),
                                        attr="get",
                                        ctx=ast.Load(),
                                    ),
                                    args=[ast.Constant(source_id), empty_dict],
                                    keywords=[],
                                ),
                                attr="get",
                                ctx=ast.Load(),
                            ),
                            args=[ast.Constant("outputs"), empty_dict],
                            keywords=[],
                        ),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("result")],
                    keywords=[],
                )

                stmts.append(
                    ast.If(
                        test=ast.Compare(
                            left=ast.Subscript(
                                value=ast.Name(id="_inputs", ctx=ast.Load()),
                                slice=target_key_const,
                                ctx=ast.Load(),
                            ),
                            ops=[ast.Is()],
                            comparators=[ast.Constant(None)],
                        ),
                        body=[
                            ast.Assign(
                                targets=[
                                    ast.Subscript(
                                        value=ast.Name(id="_inputs", ctx=ast.Load()),
                                        slice=target_key_const,
                                        ctx=ast.Store(),
                                    )
                                ],
                                value=fallback_val,
                            )
                        ],
                        orelse=[],
                    )
                )

    return stmts


def make_result_dict(node_id, node_type, node_label, outputs_expr, log_expr, error_expr):
    """
    Build an ast.Dict for the result structure.

    outputs_expr, log_expr, error_expr can be ast.AST nodes or plain values.
    """
    def to_ast(val):
        if isinstance(val, ast.AST):
            return val
        return ast.Constant(value=val)

    return ast.Dict(
        keys=[
            ast.Constant("node_id"),
            ast.Constant("node_type"),
            ast.Constant("node_label"),
            ast.Constant("outputs"),
            ast.Constant("execution_log"),
            ast.Constant("error"),
        ],
        values=[
            ast.Constant(node_id),
            ast.Constant(node_type),
            ast.Constant(node_label),
            to_ast(outputs_expr),
            to_ast(log_expr),
            to_ast(error_expr),
        ],
    )


def store_result(node_id, result_dict):
    """
    Build: results["{node_id}"] = <result_dict>
    """
    return ast.Assign(
        targets=[
            ast.Subscript(
                value=ast.Name(id="results", ctx=ast.Load()),
                slice=ast.Constant(node_id),
                ctx=ast.Store(),
            )
        ],
        value=result_dict,
    )


def on_node_result_call(node_id):
    """
    Build: if _callbacks.get("on_node_result"): _callbacks["on_node_result"](results["{node_id}"])
    """
    # test = ast.Call(
    #     func=ast.Attribute(
    #         value=ast.Call(
    #             func=ast.Attribute(
    #                 value=ast.Name(id="_callbacks", ctx=ast.Load()),
    #                 attr="get",
    #                 ctx=ast.Load(),
    #             ),
    #             args=[ast.Constant("on_node_result")],
    #             keywords=[],
    #         ),
    #         attr="__bool__",
    #         ctx=ast.Load(),
    #     ),
    #     args=[],
    #     keywords=[],
    # )
    # Simpler: just use if _callbacks.get("on_node_result"):
    return ast.If(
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
                    args=[
                        ast.Subscript(
                            value=ast.Name(id="results", ctx=ast.Load()),
                            slice=ast.Constant(node_id),
                            ctx=ast.Load(),
                        )
                    ],
                    keywords=[],
                )
            )
        ],
        orelse=[],
    )
