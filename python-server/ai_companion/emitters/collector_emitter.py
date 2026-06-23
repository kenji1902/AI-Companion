"""
Collector node emitter.
Emits AST statements for the shared-space aggregation hub.

The CollectorNode sits between source threads and the downstream DAG.
Source threads push their latest values into a thread-safe shared dict.
A single collector timer thread snapshots the dict and runs the downstream DAG.

Generated code pattern (module-level):
    _collector_lock = threading.Lock()
    _collector_data = {}
    
    def _collector_push_mic(value):
        with _collector_lock:
            _collector_data["mic"] = value
    
    def _collector_start(tick_interval, running_flag):
        def _worker():
            while running_flag:
                with _collector_lock:
                    bundle = dict(_collector_data)
                compiled_flow({"output": bundle})
                time.sleep(tick_interval)
        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        return t
"""

import ast
from .base import BaseEmitter


class CollectorEmitter(BaseEmitter):
    node_type = "collectorNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        """
        Emit the collector infrastructure.
        
        This emitter generates:
          1. The shared lock and data dict (module-level)
          2. Push function definitions (one per input handle)
          3. A collector start function that creates the timer thread
        
        These are emitted as module-level statements by the compiler.
        """
        node_label = node.get("data", {}).get("label", "Collector")
        tick_interval = config.get("tickInterval", 0.5)
        # Frontend sends milliseconds, time.sleep() expects seconds
        if isinstance(tick_interval, (int, float)) and tick_interval > 10:
            tick_interval = tick_interval / 1000.0
        auto_run = config.get("autoRun", True)
        
        stmts = []
        
        # _collector_lock = threading.Lock()
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_collector_lock", ctx=ast.Store())],
                value=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="threading", ctx=ast.Load()),
                        attr="Lock",
                        ctx=ast.Load(),
                    ),
                    args=[],
                    keywords=[],
                ),
            )
        )
        
        # _collector_data = {}
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_collector_data", ctx=ast.Store())],
                value=ast.Dict(keys=[], values=[]),
            )
        )
        
        # _flow_stop_event = threading.Event()  — used by compiled_flow to block until stop
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_flow_stop_event", ctx=ast.Store())],
                value=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="threading", ctx=ast.Load()),
                        attr="Event",
                        ctx=ast.Load(),
                    ),
                    args=[],
                    keywords=[],
                ),
            )
        )
        
        # Generate push functions for each input handle
        # Use src_key (the source handle from the upstream node) to name the push function,
        # so it matches what the InputNode's source worker emits.
        for src_id, src_key, target_key, is_fallback in inputs_schema:
            if is_fallback:
                continue
            # Determine the source name from the source handle (e.g., "mic_1" → "mic_1")
            source_name = src_key.replace("-", "_")
            func_name = f"_collector_push_{source_name}"
            # Store under the same key name so the bundle has matching keys
            store_key = source_name
            
            # def _collector_push_SOURCE(value):
            #     with _collector_lock:
            #         _collector_data["SOURCE_NAME"] = value
            push_func = ast.FunctionDef(
                name=func_name,
                args=ast.arguments(
                    posonlyargs=[],
                    args=[ast.arg(arg="value", annotation=None)],
                    vararg=None,
                    kwonlyargs=[],
                    kw_defaults=[],
                    kwarg=None,
                    defaults=[],
                ),
                body=[
                    ast.With(
                        items=[
                            ast.withitem(
                                context_expr=ast.Name(id="_collector_lock", ctx=ast.Load()),
                                optional_vars=None,
                            )
                        ],
                        body=[
                            ast.Assign(
                                targets=[
                                    ast.Subscript(
                                        value=ast.Name(id="_collector_data", ctx=ast.Store()),
                                        slice=ast.Constant(store_key),
                                        ctx=ast.Store(),
                                    )
                                ],
                                value=ast.Name(id="value", ctx=ast.Load()),
                            )
                        ],
                    )
                ],
                decorator_list=[],
                returns=None,
            )
            stmts.append(push_func)
        
        # Generate the collector start function
        # def _collector_start(tick_interval, running, callbacks, results, collector_id, clear_ids, auto_run):
        #     def _worker():
        #         while running:
        #             bundle = _collector_snapshot(_collector_lock, _collector_data)
        #             if bundle:
        #                 results["NODE_ID"] = {"outputs": {"output": bundle}}
        #                 if auto_run:
        #                     for cid in clear_ids: results.pop(cid, None)
        #                     compiled_flow(results, callbacks)
        #             time.sleep(tick_interval)
        
        worker_func = ast.FunctionDef(
            name="_worker",
            args=ast.arguments(
                posonlyargs=[],
                args=[
                    ast.arg(arg="callbacks", annotation=None),
                    ast.arg(arg="results", annotation=None),
                    ast.arg(arg="collector_id", annotation=None),
                    ast.arg(arg="clear_ids", annotation=None),
                    ast.arg(arg="auto_run", annotation=None),
                ],
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[],
            ),
            body=[
                ast.While(
                    test=ast.BoolOp(
                        op=ast.And(),
                        values=[
                            ast.Name(id="running", ctx=ast.Load()),
                            ast.UnaryOp(
                                op=ast.Not(),
                                operand=ast.Call(
                                    func=ast.Attribute(
                                        value=ast.Name(id="_flow_stop_event", ctx=ast.Load()),
                                        attr="is_set",
                                        ctx=ast.Load(),
                                    ),
                                    args=[],
                                    keywords=[],
                                ),
                            ),
                        ],
                    ),
                    body=[
                        # bundle = _collector_snapshot(_collector_lock, _collector_data)
                        ast.Assign(
                            targets=[ast.Name(id="_bundle", ctx=ast.Store())],
                            value=ast.Call(
                                func=ast.Name(id="_collector_snapshot", ctx=ast.Load()),
                                args=[
                                    ast.Name(id="_collector_lock", ctx=ast.Load()),
                                    ast.Name(id="_collector_data", ctx=ast.Load()),
                                ],
                                keywords=[],
                            ),
                        ),
                        # Only run downstream DAG if the bundle has data (skip first
                        # empty tick before source threads have pushed anything)
                        ast.If(
                            test=ast.Name(id="_bundle", ctx=ast.Load()),
                            body=[
                                # Store bundle as collector's output in shared results dict
                                # results[collector_id] = {"outputs": {"output": _bundle}, ...}
                        ast.Assign(
                            targets=[
                                ast.Subscript(
                                    value=ast.Name(id="results", ctx=ast.Store()),
                                    slice=ast.Name(id="collector_id", ctx=ast.Load()),
                                    ctx=ast.Store(),
                                )
                            ],
                            value=ast.Dict(
                                keys=[
                                    ast.Constant("node_id"),
                                    ast.Constant("node_type"),
                                    ast.Constant("outputs"),
                                ],
                                values=[
                                    ast.Name(id="collector_id", ctx=ast.Load()),
                                    ast.Constant("collectorNode"),
                                    ast.Dict(
                                        keys=[ast.Constant("output")],
                                        values=[ast.Name(id="_bundle", ctx=ast.Load())],
                                    ),
                                ],
                            ),
                        ),
                        # Fire on_node_result for the collector itself
                        # if callbacks.get("on_node_result"):
                        #     callbacks["on_node_result"](results[collector_id])
                        ast.If(
                            test=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="callbacks", ctx=ast.Load()),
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
                                            value=ast.Name(id="callbacks", ctx=ast.Load()),
                                            slice=ast.Constant("on_node_result"),
                                            ctx=ast.Load(),
                                        ),
                                        args=[
                                            ast.Subscript(
                                                value=ast.Name(id="results", ctx=ast.Load()),
                                                slice=ast.Name(id="collector_id", ctx=ast.Load()),
                                                ctx=ast.Load(),
                                            ),
                                        ],
                                        keywords=[],
                                    ),
                                ),
                            ],
                            orelse=[],
                        ),
                        # Clear downstream node results so they re-execute with fresh data
                        # Only when auto_run is enabled
                        ast.If(
                            test=ast.Name(id="auto_run", ctx=ast.Load()),
                            body=[
                                # for _cid in clear_ids: results.pop(_cid, None)
                                ast.For(
                                    target=ast.Name(id="_cid", ctx=ast.Store()),
                                    iter=ast.Name(id="clear_ids", ctx=ast.Load()),
                                    body=[
                                        ast.Expr(
                                            value=ast.Call(
                                                func=ast.Attribute(
                                                    value=ast.Name(id="results", ctx=ast.Load()),
                                                    attr="pop",
                                                    ctx=ast.Load(),
                                                ),
                                                args=[ast.Name(id="_cid", ctx=ast.Load()), ast.Constant(None)],
                                                keywords=[],
                                            ),
                                        ),
                                    ],
                                    orelse=[],
                                ),
                                # Run compiled_flow in a separate daemon thread so the
                                # collector worker keeps ticking. Otherwise a downstream
                                # scope node with a while True loop would block the
                                # collector worker thread permanently, preventing new
                                # data from being produced.
                                ast.Expr(
                                    value=ast.Call(
                                        func=ast.Attribute(
                                            value=ast.Call(
                                                func=ast.Attribute(
                                                    value=ast.Name(id="threading", ctx=ast.Load()),
                                                    attr="Thread",
                                                    ctx=ast.Load(),
                                                ),
                                                args=[],
                                                keywords=[
                                                    ast.keyword(
                                                        arg="target",
                                                        value=ast.Name(id="compiled_flow", ctx=ast.Load()),
                                                    ),
                                                    ast.keyword(
                                                        arg="args",
                                                        value=ast.Tuple(
                                                            elts=[
                                                                ast.Name(id="results", ctx=ast.Load()),
                                                                ast.Name(id="callbacks", ctx=ast.Load()),
                                                            ],
                                                            ctx=ast.Load(),
                                                        ),
                                                    ),
                                                    ast.keyword(
                                                        arg="daemon",
                                                        value=ast.Constant(True),
                                                    ),
                                                ],
                                            ),
                                            attr="start",
                                            ctx=ast.Load(),
                                        ),
                                        args=[],
                                        keywords=[],
                                    ),
                                ),
                            ],
                            orelse=[],
                        ),
                            ],  # end of if-body
                            orelse=[],
                        ),  # end of if _bundle:
                        # time.sleep(tick_interval)
                        ast.Expr(
                            value=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="time", ctx=ast.Load()),
                                    attr="sleep",
                                    ctx=ast.Load(),
                                ),
                                args=[ast.Name(id="tick_interval", ctx=ast.Load())],
                                keywords=[],
                            ),
                        ),
                    ],
                    orelse=[],
                ),
            ],
            decorator_list=[],
            returns=None,
        )
        
        collector_start_func = ast.FunctionDef(
            name="_collector_start",
            args=ast.arguments(
                posonlyargs=[],
                args=[
                    ast.arg(arg="tick_interval", annotation=None),
                    ast.arg(arg="running", annotation=None),
                    ast.arg(arg="callbacks", annotation=None),
                    ast.arg(arg="results", annotation=None),
                    ast.arg(arg="collector_id", annotation=None),
                    ast.arg(arg="clear_ids", annotation=None),
                    ast.arg(arg="auto_run", annotation=None),
                ],
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[ast.Constant(None), ast.Constant(None), ast.Constant(True)],
            ),
            body=[
                worker_func,
                # t = threading.Thread(target=_worker, args=(callbacks, results, collector_id), daemon=True)
                ast.Assign(
                    targets=[ast.Name(id="_t", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="threading", ctx=ast.Load()),
                            attr="Thread",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[
                            ast.keyword(arg="target", value=ast.Name(id="_worker", ctx=ast.Load())),
                            ast.keyword(arg="args", value=ast.Tuple(
                                elts=[
                                    ast.Name(id="callbacks", ctx=ast.Load()),
                                    ast.Name(id="results", ctx=ast.Load()),
                                    ast.Name(id="collector_id", ctx=ast.Load()),
                                    ast.Name(id="clear_ids", ctx=ast.Load()),
                                    ast.Name(id="auto_run", ctx=ast.Load()),
                                ],
                                ctx=ast.Load(),
                            )),
                            ast.keyword(arg="daemon", value=ast.Constant(True)),
                        ],
                    ),
                ),
                # _t.start()
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="_t", ctx=ast.Load()),
                            attr="start",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[],
                    ),
                ),
                # return _t
                ast.Return(value=ast.Name(id="_t", ctx=ast.Load())),
            ],
            decorator_list=[],
            returns=None,
        )
        stmts.append(collector_start_func)
        
        return stmts
    
    def emit_push_call(self, source_name: str, value_expr: ast.expr) -> ast.stmt:
        """
        Emit a call to a collector push function.
        
        Used by the InputEmitter to push source thread results.
        
        Args:
            source_name: the source handle name (e.g., "source_mic")
            value_expr: AST expression for the value to push
        
        Returns:
            ast.Expr: _collector_push_SOURCE(value_expr)
        """
        func_name = f"_collector_push_{source_name}"
        return ast.Expr(
            value=ast.Call(
                func=ast.Name(id=func_name, ctx=ast.Load()),
                args=[value_expr],
                keywords=[],
            ),
        )
    
    def emit_collector_start_call(self, tick_interval: float, collector_id: str, running_var: str = "_running") -> list:
        """
        Emit statements to start the collector timer thread inside compiled_flow.
        
        Returns:
            list[ast.stmt]: 
                _collector_start(TICK_INTERVAL, _running, _callbacks, results, COLLECTOR_ID)
        """
        return [
            ast.Expr(
                value=ast.Call(
                    func=ast.Name(id="_collector_start", ctx=ast.Load()),
                    args=[
                        ast.Constant(tick_interval),
                        ast.Name(id=running_var, ctx=ast.Load()),
                        ast.Name(id="_callbacks", ctx=ast.Load()),
                        ast.Name(id="results", ctx=ast.Load()),
                        ast.Constant(collector_id),
                    ],
                    keywords=[],
                ),
            ),
        ]
