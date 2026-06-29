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
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, subsc_store, dict_lit,
    name, constant, getattr_chain,
)
from ..utils.emitter_utils import make_result_dict, store_result, on_node_result_call


class InputEmitter(BaseEmitter):
    node_type = "inputNode"

    def emit(self, ctx: EmitContext) -> list:
        """
        Emit source worker thread definitions and startup code.

        The config is expected to contain (injected by the compiler):
          - sources: list of source config dicts [{type, device, ...}, ...]
          - _preprocessing_codes: dict of source_key -> preprocessing code string
          - _collector_push_fn_prefix: str, prefix for push function names

        Each source gets its own thread. The collector timer thread
        aggregates their latest values and runs the downstream DAG.
        """
        sources = ctx.config.get("sources", [])
        node_label = ctx.node.get("data", {}).get("label", "Input")

        # If no sources configured, behave as a simple static value (backward compat)
        if not sources:
            return self._emit_static_value(ctx.node_id, ctx.node, ctx.config, node_label)

        stmts = []

        # _running = True (flag kept for _collector_start compatibility)
        stmts.append(assign("_running", constant(True)))

        # Store a result for the input node itself (BEFORE starting threads, so
        # source workers can safely do results[id]['outputs'][key] = value)
        output_pairs = {"status": "listening"}
        for src in sources:
            sk = src.get("key", "")
            if sk:
                output_pairs[sk] = None
        
        outputs_expr = ast.Dict(
            keys=[constant(k) for k in output_pairs],
            values=[constant(v) for v in output_pairs.values()],
        )
        
        result_dict = make_result_dict(
            ctx.node_id, "inputNode", node_label,
            outputs_expr=outputs_expr,
            log_expr=dict_lit({"sources": len(sources)}),
            error_expr=constant(None),
        )
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        # For each source, define a worker function and start its thread
        for i, src in enumerate(sources):
            source_type = src.get("type", "unknown")
            source_key = src.get("key", f"source_{i}")
            source_name = source_key.replace("-", "_")
            func_name = f"_source_worker_{source_name}"

            # Get preprocessing code injected by compiler (or empty)
            preprocessing_code = ctx.config.get("_preprocessing_codes", {}).get(source_key, "")

            # Read interval
            read_interval = src.get("interval", 0.05)

            # Build the worker while loop body
            loop_body = []

            loop_body.append(
                ast.Try(
                    body=[
                        assign("_source_data", call("_read_source", constant(source_type))),
                    ],
                    handlers=[
                        ast.ExceptHandler(
                            type=name("Exception"),
                            name="_src_err",
                            body=[
                                ast.Expr(value=call(
                                    getattr_chain("time", "sleep"), constant(1.0),
                                )),
                                ast.Continue(),
                            ],
                        )
                    ],
                    orelse=[],
                    finalbody=[],
                )
            )

            # results["input_id"]["outputs"]["source_key"] = _source_data
            loop_body.append(assign(
                subsc_store(subsc_store(subsc_store(
                    name("results"), constant(ctx.node_id)
                ), constant("outputs")), constant(source_key)),
                name("_source_data"),
            ))

            # Insert preprocessing code (compiler-injected) after storing source data,
            # so it can resolve its upstream input from results["inputId"]["outputs"]["source_key"]
            if preprocessing_code:
                preproc_ast = ast.parse(preprocessing_code.strip(), mode="exec")
                loop_body.extend(preproc_ast.body)

            # Determine the push value — use preprocessing output if available,
            # otherwise push the raw _source_data
            push_expr_str = ctx.config.get("_preprocessing_push_exprs", {}).get(source_key, "")
            if push_expr_str:
                push_value_expr = ast.parse(push_expr_str.strip(), mode="eval").body
            else:
                push_value_expr = ast.Name(id="_source_data", ctx=ast.Load())

            loop_body.append(
                ast.Expr(value=call(
                    "_collector_push",
                    name("_collector_lock"), name("_collector_data"),
                    constant(source_key), push_value_expr,
                ))
            )

            # time.sleep(read_interval)
            loop_body.append(
                ast.Expr(value=call(
                    getattr_chain("time", "sleep"), constant(read_interval),
                ))
            )

            # while not _flow_stop_event.is_set(): ... loop body ...
            while_loop = ast.While(
                test=ast.UnaryOp(
                    op=ast.Not(),
                    operand=call(getattr_chain("_flow_stop_event", "is_set")),
                ),
                body=loop_body,
                orelse=[],
            )

            # Define the worker function
            worker_func = ast.FunctionDef(
                name=func_name,
                args=ast.arguments(
                    posonlyargs=[], args=[],
                    vararg=None, kwonlyargs=[], kw_defaults=[],
                    kwarg=None, defaults=[],
                ),
                body=[while_loop],
                decorator_list=[],
                returns=None,
            )
            stmts.append(worker_func)

            # _t = threading.Thread(target=..., daemon=True)
            stmts.append(assign(
                f"_t_{source_name}",
                call(getattr_chain("threading", "Thread"),
                     target=name(func_name), daemon=constant(True)),
            ))

            # _t.start()
            stmts.append(
                ast.Expr(value=call(
                    getattr_chain(f"_t_{source_name}", "start"),
                ))
            )

        # Start the collector timer thread (before blocking wait)
        # The collector_id and tick_interval are injected by the compiler.
        collector_id = ctx.config.get("_collector_node_id")
        auto_run = True
        tick_interval = 0.5
        clear_ids = []
        if collector_id:
            tick_interval = ctx.config.get("_collector_tick_interval", 0.5)
            clear_ids = ctx.config.get("_collector_downstream_ids", [])
            auto_run = ctx.config.get("_collector_auto_run", True)
            stmts.append(
                ast.Expr(value=call(
                    "_collector_start",
                    constant(tick_interval), name("_running"),
                    name("_callbacks"), name("results"),
                    constant(collector_id), constant(clear_ids),
                    constant(auto_run),
                ))
            )

        # Block until stop is requested — keeps compiled_flow alive
        if auto_run:
            stmts.append(
                ast.Expr(value=call(
                    getattr_chain("_flow_stop_event", "wait"),
                ))
            )
            stmts.append(assign("_running", constant(False)))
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

        stmts.append(assign("_input_value", constant(value)))

        result_dict = make_result_dict(
            node_id, "inputNode", node_label,
            outputs_expr=dict_lit({"output": name("_input_value")}),
            log_expr=dict_lit({"value": name("_input_value")}),
            error_expr=constant(None),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts
