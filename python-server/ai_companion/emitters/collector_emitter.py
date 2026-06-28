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
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, subsc_store, dict_lit,
    name, constant, getattr_chain, for_loop,
)


class CollectorEmitter(BaseEmitter):
    node_type = "collectorNode"

    def emit(self, ctx: EmitContext) -> list:
        """
        Emit the collector infrastructure.
        
        This emitter generates:
          1. The shared lock and data dict (module-level)
          2. Push function definitions (one per input handle)
          3. A collector start function that creates the timer thread
        
        These are emitted as module-level statements by the compiler.
        """
        node_label = ctx.node.get("data", {}).get("label", "Collector")
        tick_interval = ctx.config.get("tickInterval", 0.5)
        # Frontend sends milliseconds, time.sleep() expects seconds
        if isinstance(tick_interval, (int, float)) and tick_interval > 10:
            tick_interval = tick_interval / 1000.0
        auto_run = ctx.config.get("autoRun", True)
        
        stmts = []
        
        # _collector_lock = threading.Lock()
        stmts.append(assign("_collector_lock",
                            call(getattr_chain("threading", "Lock"))))
        
        # _collector_data = {}
        stmts.append(assign("_collector_data", ast.Dict(keys=[], values=[])))
        
        # _flow_stop_event = threading.Event()
        stmts.append(assign("_flow_stop_event",
                            call(getattr_chain("threading", "Event"))))
        
        # Generate push functions for each input handle
        # Use src_key (the source handle from the upstream node) to name the push function,
        # so it matches what the InputNode's source worker emits.
        for src_id, src_key, target_key, is_fallback in ctx.inputs_schema:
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
                    vararg=None, kwonlyargs=[],
                    kw_defaults=[], kwarg=None, defaults=[],
                ),
                body=[
                    ast.With(
                        items=[
                            ast.withitem(
                                context_expr=name("_collector_lock"),
                                optional_vars=None,
                            )
                        ],
                        body=[
                            assign(subsc_store(name("_collector_data"), constant(store_key)),
                                   name("value")),
                        ],
                    )
                ],
                decorator_list=[],
                returns=None,
            )
            stmts.append(push_func)
        
        # _dag_running = threading.Event()
        stmts.append(assign("_dag_running",
                            call(getattr_chain("threading", "Event"))))
        
        # Generate the collector start function
        # def _collector_start(tick_interval, running, callbacks, results, collector_id, clear_ids, auto_run):
        #     def _worker():
        #         while running:
        #             bundle = _collector_snapshot(_collector_lock, _collector_data)
        #             if bundle:
        #                 results["NODE_ID"] = {"outputs": {"output": bundle}}
        #                 if auto_run:
        #                     # DAG overlap protection (skip mode)
        #                     if _dag_running.is_set():
        #                         # Previous DAG still running — skip this tick
        #                         pass
        #                     else:
        #                         _dag_running.set()
        #                         for cid in clear_ids: results.pop(cid, None)
        #                         try:
        #                             compiled_flow(results, callbacks)
        #                         finally:
        #                             _dag_running.clear()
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
                            name("running"),
                            ast.UnaryOp(
                                op=ast.Not(),
                                operand=call(getattr_chain("_flow_stop_event", "is_set")),
                            ),
                        ],
                    ),
                    body=[
                        assign("_bundle", call("_collector_snapshot",
                                                 name("_collector_lock"), name("_collector_data"))),
                        ast.If(
                            test=name("_bundle"),
                            body=[
                                # Store bundle as collector's output in shared results dict
                                # results[collector_id] = {"outputs": {"output": _bundle}, ...}
                        assign(
                            subsc_store(name("results"), name("collector_id")),
                            dict_lit({
                                "node_id": name("collector_id"),
                                "node_type": "collectorNode",
                                "outputs": dict_lit({"output": name("_bundle")}),
                            }),
                        ),
                        # Fire on_node_result if callback registered
                        ast.If(
                            test=call(getattr_chain("callbacks", "get"), constant("on_node_result")),
                            body=[
                                ast.Expr(value=call(
                                    subsc("callbacks", "on_node_result"),
                                    subsc(name("results"), name("collector_id")),
                                )),
                            ],
                            orelse=[],
                        ),
                        # DAG overlap protection (skip mode) + downstream execution
                        # Only when auto_run is enabled
                        ast.If(
                            test=ast.Name(id="auto_run", ctx=ast.Load()),
                            body=[
                                # if _dag_running.is_set(): skip this tick (overlap protection)
                                ast.If(
                                    test=call(getattr_chain("_dag_running", "is_set")),
                                    body=[ast.Pass()],
                                    orelse=[
                                        ast.Expr(value=call(getattr_chain("_dag_running", "set"))),
                                        # for cid in clear_ids: results.pop(cid, None)
                                        for_loop("_cid", name("clear_ids"), [
                                            ast.Expr(value=call(
                                                getattr_chain("results", "pop"),
                                                name("_cid"), constant(None),
                                            )),
                                        ]),
                                        # try: threading.Thread(...).start() finally: _dag_running.clear()
                                        ast.Try(
                                            body=[
                                                ast.Expr(value=call(
                                                    getattr_chain(
                                                        call(getattr_chain("threading", "Thread"),
                                                             target=name("compiled_flow"),
                                                             args=ast.Tuple(
                                                                 elts=[name("results"), name("callbacks")],
                                                                 ctx=ast.Load(),
                                                             ),
                                                             daemon=constant(True)),
                                                        "start",
                                                    ),
                                                )),
                                            ],
                                            handlers=[],
                                            orelse=[],
                                            finalbody=[
                                                ast.Expr(value=call(getattr_chain("_dag_running", "clear"))),
                                            ],
                                        ),
                                    ],
                                ),
                            ],
                            orelse=[],
                        ),
                            ],  # end of if-body
                            orelse=[],
                        ),  # end of if _bundle:
                        ast.Expr(value=call(
                            getattr_chain("time", "sleep"), name("tick_interval"),
                        )),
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
                    ast.arg(arg="tick_interval"),
                    ast.arg(arg="running"),
                    ast.arg(arg="callbacks"),
                    ast.arg(arg="results"),
                    ast.arg(arg="collector_id"),
                    ast.arg(arg="clear_ids"),
                    ast.arg(arg="auto_run"),
                ],
                vararg=None, kwonlyargs=[],
                kw_defaults=[], kwarg=None, defaults=[],
            ),
            body=[
                worker_func,
                assign("_t", call(
                    getattr_chain("threading", "Thread"),
                    target=name("_worker"),
                    args=ast.Tuple(
                        elts=[
                            name("callbacks"), name("results"),
                            name("collector_id"), name("clear_ids"),
                            name("auto_run"),
                        ],
                        ctx=ast.Load(),
                    ),
                    daemon=constant(True),
                )),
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
    
    def emit_push_call(self, source_name: str, value_expr) -> ast.stmt:
        """
        Emit a call to a collector push function.
        Used by the InputEmitter to push source thread results.
        """
        func_name = f"_collector_push_{source_name}"
        return ast.Expr(value=call(name(func_name), value_expr))
    
    def emit_collector_start_call(self, tick_interval: float, collector_id: str, running_var: str = "_running") -> list:
        """Emit statement to start the collector timer thread inside compiled_flow."""
        return [
            ast.Expr(value=call(
                "_collector_start",
                constant(tick_interval),
                name(running_var), name("_callbacks"), name("results"),
                constant(collector_id),
            )),
        ]
