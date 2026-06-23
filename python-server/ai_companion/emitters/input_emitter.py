"""
Input node emitter — Multi-source perception hub.

Emits AST statements for persistent source worker threads.
Each source thread:
  1. Reads data from its device (microphone, camera, screen, etc.)
  2. Runs preprocessing nodes (injected by compiler as _preprocessing_code)
  3. Pushes the result to the CollectorNode's shared dict

The InputNode no longer emits a one-shot value. Instead, it emits
background threads that continuously read and push data.
"""

import ast
from .base import BaseEmitter
from ..emitter_utils import make_result_dict, store_result, on_node_result_call


class InputEmitter(BaseEmitter):
    node_type = "inputNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None, voice_config=None) -> list:
        """
        Emit source worker thread definitions and startup code.

        The config is expected to contain (injected by the compiler):
          - sources: list of source config dicts [{type, device, ...}, ...]
          - _preprocessing_codes: dict of source_key -> preprocessing code string
          - _collector_push_fn_prefix: str, prefix for push function names

        Each source gets its own thread. The collector timer thread
        aggregates their latest values and runs the downstream DAG.
        """
        sources = config.get("sources", [])
        node_label = node.get("data", {}).get("label", "Input")

        # If no sources configured, behave as a simple static value (backward compat)
        if not sources:
            return self._emit_static_value(node_id, node, config, node_label)

        stmts = []

        # _running = True (flag kept for _collector_start compatibility)
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_running", ctx=ast.Store())],
                value=ast.Constant(True),
            )
        )

        # Store a result for the input node itself (BEFORE starting threads, so
        # source workers can safely do results[id]['outputs'][key] = value)
        outputs_dict_keys = [ast.Constant("status")]
        outputs_dict_values = [ast.Constant("listening")]
        for src in sources:
            sk = src.get("key", "")
            if sk:
                outputs_dict_keys.append(ast.Constant(sk))
                outputs_dict_values.append(ast.Constant(None))
        
        result_dict = make_result_dict(
            node_id, "inputNode", node_label,
            outputs_expr=ast.Dict(
                keys=outputs_dict_keys,
                values=outputs_dict_values,
            ),
            log_expr=ast.Dict(
                keys=[ast.Constant("sources")],
                values=[ast.Constant(len(sources))],
            ),
            error_expr=ast.Constant(None),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        # For each source, define a worker function and start its thread
        for i, src in enumerate(sources):
            source_type = src.get("type", "unknown")
            source_key = src.get("key", f"source_{i}")
            source_name = source_key.replace("-", "_")
            func_name = f"_source_worker_{source_name}"

            # Get preprocessing code injected by compiler (or empty)
            preprocessing_code = config.get("_preprocessing_codes", {}).get(source_key, "")

            # Read interval
            read_interval = src.get("interval", 0.05)

            # Build the worker while loop body
            loop_body = []

            # try: _source_data = _read_source(CONFIG)
            # except: sleep(1); continue
            loop_body.append(
                ast.Try(
                    body=[
                        ast.Assign(
                            targets=[ast.Name(id="_source_data", ctx=ast.Store())],
                            value=ast.Call(
                                func=ast.Name(id="_read_source", ctx=ast.Load()),
                                args=[ast.Constant(source_type)],
                                keywords=[],
                            ),
                        ),
                    ],
                    handlers=[
                        ast.ExceptHandler(
                            type=ast.Name(id="Exception", ctx=ast.Load()),
                            name="_src_err",
                            body=[
                                ast.Expr(
                                    value=ast.Call(
                                        func=ast.Attribute(
                                            value=ast.Name(id="time", ctx=ast.Load()),
                                            attr="sleep",
                                            ctx=ast.Load(),
                                        ),
                                        args=[ast.Constant(1.0)],
                                        keywords=[],
                                    ),
                                ),
                                ast.Continue(),
                            ],
                        )
                    ],
                    orelse=[],
                    finalbody=[],
                )
            )

            # Store in results dict FIRST so preprocessing code can read its input
            # results["input_id"]["outputs"]["source_key"] = _source_data
            loop_body.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Subscript(
                                value=ast.Subscript(
                                    value=ast.Name(id="results", ctx=ast.Store()),
                                    slice=ast.Constant(node_id),
                                    ctx=ast.Store(),
                                ),
                                slice=ast.Constant("outputs"),
                                ctx=ast.Store(),
                            ),
                            slice=ast.Constant(source_key),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Name(id="_source_data", ctx=ast.Load()),
                )
            )

            # Insert preprocessing code (compiler-injected) after storing source data,
            # so it can resolve its upstream input from results["inputId"]["outputs"]["source_key"]
            if preprocessing_code:
                preproc_ast = ast.parse(preprocessing_code.strip(), mode="exec")
                loop_body.extend(preproc_ast.body)

            # Determine the push value — use preprocessing output if available,
            # otherwise push the raw _source_data
            push_expr_str = config.get("_preprocessing_push_exprs", {}).get(source_key, "")
            if push_expr_str:
                push_value_expr = ast.parse(push_expr_str.strip(), mode="eval").body
            else:
                push_value_expr = ast.Name(id="_source_data", ctx=ast.Load())

            # _collector_push(_collector_lock, _collector_data, "SOURCE_KEY", push_value)
            loop_body.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="_collector_push", ctx=ast.Load()),
                        args=[
                            ast.Name(id="_collector_lock", ctx=ast.Load()),
                            ast.Name(id="_collector_data", ctx=ast.Load()),
                            ast.Constant(source_key),
                            push_value_expr,
                        ],
                        keywords=[],
                    ),
                )
            )

            # time.sleep(read_interval)
            loop_body.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="time", ctx=ast.Load()),
                            attr="sleep",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Constant(read_interval)],
                        keywords=[],
                    ),
                )
            )

            # while not _flow_stop_event.is_set(): ... loop body ...
            while_loop = ast.While(
                test=ast.UnaryOp(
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
                body=loop_body,
                orelse=[],
            )

            # Define the worker function
            worker_func = ast.FunctionDef(
                name=func_name,
                args=ast.arguments(
                    posonlyargs=[],
                    args=[],
                    vararg=None,
                    kwonlyargs=[],
                    kw_defaults=[],
                    kwarg=None,
                    defaults=[],
                ),
                body=[while_loop],
                decorator_list=[],
                returns=None,
            )
            stmts.append(worker_func)

            # _t = threading.Thread(target=_source_worker_..., daemon=True)
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id=f"_t_{source_name}", ctx=ast.Store())],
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
                                value=ast.Name(id=func_name, ctx=ast.Load()),
                            ),
                            ast.keyword(arg="daemon", value=ast.Constant(True)),
                        ],
                    ),
                )
            )

            # _t.start()
            stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id=f"_t_{source_name}", ctx=ast.Store()),
                            attr="start",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[],
                    ),
                )
            )

        # Start the collector timer thread (before blocking wait)
        # The collector_id and tick_interval are injected by the compiler.
        collector_id = config.get("_collector_node_id")
        if collector_id:
            tick_interval = config.get("_collector_tick_interval", 0.5)
            clear_ids = config.get("_collector_downstream_ids", [])
            auto_run = config.get("_collector_auto_run", True)
            # _collector_start(tick_interval, _running, _callbacks, results, collector_id, clear_ids, auto_run)
            stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="_collector_start", ctx=ast.Load()),
                        args=[
                            ast.Constant(tick_interval),
                            ast.Name(id="_running", ctx=ast.Load()),
                            ast.Name(id="_callbacks", ctx=ast.Load()),
                            ast.Name(id="results", ctx=ast.Load()),
                            ast.Constant(collector_id),
                            ast.Constant(clear_ids),
                            ast.Constant(auto_run),
                        ],
                        keywords=[],
                    ),
                )
            )

        # Block until stop is requested — keeps compiled_flow alive
        # Only block when auto_run is True (passive mode lets scope loop instead)
        if auto_run:
            stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="_flow_stop_event", ctx=ast.Load()),
                            attr="wait",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[],
                    ),
                )
            )
            # When stop is requested, clear _running for threads to exit
            # _running = False
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_running", ctx=ast.Store())],
                    value=ast.Constant(False),
                )
            )
        else:
            # Passive mode: let compiled_flow continue so downstream nodes run.
            # The scope node manages its own loop internally.
            # _running stays True until _flow_stop_event is set.
            pass

        return stmts

    def _emit_static_value(self, node_id, node, config, node_label):
        """Fallback: emit a simple static value (backward compat for non-multi-source mode)."""
        stmts = []
        description = config.get("description", "")
        value = description or f"[{self.node_type}]"

        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_input_value", ctx=ast.Store())],
                value=ast.Constant(value),
            )
        )

        result_dict = make_result_dict(
            node_id, "inputNode", node_label,
            outputs_expr=ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_input_value", ctx=ast.Load())],
            ),
            log_expr=ast.Dict(
                keys=[ast.Constant("value")],
                values=[ast.Name(id="_input_value", ctx=ast.Load())],
            ),
            error_expr=ast.Constant(None),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts
