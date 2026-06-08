"""
LLM node emitter.
Emits AST statements that call an LLM (Ollama or DeepSeek) with system prompt
and user message, supporting tool calls and variable interpolation.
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


class LlmEmitter(BaseEmitter):
    node_type = "llmNode"

    def emit(self, node_id: str, node: dict, inputs_schema: list, config: dict) -> list:
        node_label = node.get("data", {}).get("label", "LLM")
        model = config.get("model", "ollama")
        ollama_model = config.get("ollamaModel", "mistral")
        deepseek_model = config.get("deepseekModel", "deepseek-chat")
        tool_configs = config.get("tools", {})
        static_system_prompt = config.get("systemPrompt", "")
        static_user_message = config.get("userMessage", "")

        stmts = []
        stmts.extend(resolve_inputs_stmts(node_id, inputs_schema))

        # Set config variables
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

        # Delegate to the preamble-defined _run_llm helper
        # _run_llm(_model, _ollama_model, _deepseek_model, _static_system_prompt,
        #          _static_user_message, _tool_configs, _inputs) -> (output, error)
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

        result_dict = make_result_dict(
            node_id, "llmNode", node_label,
            outputs_expr=ast.Dict(
                keys=[ast.Constant("output")],
                values=[ast.Name(id="_llm_output", ctx=ast.Load())],
            ),
            log_expr=ast.Dict(
                keys=[ast.Constant("model"), ast.Constant("prompt"), ast.Constant("response")],
                values=[
                    ast.Name(id="_model", ctx=ast.Load()),
                    ast.Name(id="_messages", ctx=ast.Load()) if False else ast.Constant("(built at runtime)"),
                    ast.Name(id="_llm_output", ctx=ast.Load()),
                ],
            ),
            error_expr=ast.Name(id="_llm_error", ctx=ast.Load()),
        )
        stmts.append(store_result(node_id, result_dict))
        stmts.append(on_node_result_call(node_id))

        return stmts

