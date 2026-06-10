"""
LLM node emitter.
Emits AST statements that call an LLM (Ollama or DeepSeek) with system prompt
and user message, supporting tool calls, variable interpolation, function handles,
and async execution.
"""

import ast
import json
from .base import BaseEmitter
from ..emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)
from ..emitter_fn_deps import emit_fn_dependency_block


class LlmEmitter(BaseEmitter):
    node_type = "llmNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict,
             function_handles=None, node_map=None, fn_schemas_map=None,
             async_output_map=None, function_handle_map=None,
             regular_schemas_map=None) -> list:
        node_label = node.get("data", {}).get("label", "LLM")
        model = config.get("model", "ollama")
        ollama_model = config.get("ollamaModel", "mistral")
        deepseek_model = config.get("deepseekModel", "deepseek-chat")
        tool_configs = config.get("tools", {})
        static_system_prompt = config.get("systemPrompt", "")
        static_user_message = config.get("userMessage", "")
        async_mode = config.get("asyncMode", False)

        stmts = []

        # Step 1: Resolve regular inputs
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Step 2: If this node has function handles, emit inline upstream execution
        if function_handles:
            for source_id, fn_name, is_async in function_handles:
                fn_stmts = emit_fn_dependency_block(
                    source_id, fn_name, is_async,
                    node_map, fn_schemas_map, async_output_map,
                    function_handle_map=function_handle_map,
                )
                stmts.extend(fn_stmts)

        # Step 3: Set config variables
        config_vars = {
            "_model": model,
            "_ollama_model": ollama_model,
            "_deepseek_model": deepseek_model,
            "_static_system_prompt": static_system_prompt,
            "_static_user_message": static_user_message,
            "_tool_configs": tool_configs,
        }
        for var_name, var_val in config_vars.items():
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id=var_name, ctx=ast.Store())],
                    value=ast.Constant(var_val),
                )
            )

        # Step 4: Call the LLM (async or sync)
        if async_mode:
            # Async mode: store the Future in result directly.
            # _async_run_llm returns a Future[(output, error)].
            # Downstream fn-handle consumers resolve it via _resolve_fn_dependency.
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_llm_future", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Name(id="_async_run_llm", ctx=ast.Load()),
                        args=[
                            ast.Name(id="_model", ctx=ast.Load()),
                            ast.Name(id="_ollama_model", ctx=ast.Load()),
                            ast.Name(id="_deepseek_model", ctx=ast.Load()),
                            ast.Name(id="_static_system_prompt", ctx=ast.Load()),
                            ast.Name(id="_static_user_message", ctx=ast.Load()),
                            ast.Name(id="_tool_configs", ctx=ast.Load()),
                            ast.Name(id="_inputs", ctx=ast.Load()),
                        ],
                        keywords=[],
                    ),
                )
            )
            outputs_dict = ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_llm_future", ctx=ast.Load())],
            )
            # Error will be resolved when the Future is consumed
            error_expr = ast.Constant(None)
        else:
            stmts.append(
                ast.Assign(
                    targets=[
                        ast.Tuple(
                            elts=[
                                ast.Name(id="_llm_output", ctx=ast.Store()),
                                ast.Name(id="_llm_error", ctx=ast.Store()),
                            ],
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Call(
                        func=ast.Name(id="_run_llm", ctx=ast.Load()),
                        args=[
                            ast.Name(id="_model", ctx=ast.Load()),
                            ast.Name(id="_ollama_model", ctx=ast.Load()),
                            ast.Name(id="_deepseek_model", ctx=ast.Load()),
                            ast.Name(id="_static_system_prompt", ctx=ast.Load()),
                            ast.Name(id="_static_user_message", ctx=ast.Load()),
                            ast.Name(id="_tool_configs", ctx=ast.Load()),
                            ast.Name(id="_inputs", ctx=ast.Load()),
                        ],
                        keywords=[],
                    ),
                )
            )
            outputs_dict = ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_llm_output", ctx=ast.Load())],
            )
            error_expr = ast.Name(id="_llm_error", ctx=ast.Load())

        # Step 5: Store result
        if async_mode:
            log_response = ast.Name(id="_llm_future", ctx=ast.Load())
        else:
            log_response = ast.Name(id="_llm_output", ctx=ast.Load())
        result_dict = make_result_dict(
            node_id, "llmNode", node_label,
            outputs_expr=outputs_dict,
            log_expr=ast.Dict(
                keys=[ast.Constant("model"), ast.Constant("prompt"), ast.Constant("response")],
                values=[
                    ast.Name(id="_model", ctx=ast.Load()),
                    ast.Constant("(built at runtime)"),
                    log_response,
                ],
            ),
            error_expr=error_expr,
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts

