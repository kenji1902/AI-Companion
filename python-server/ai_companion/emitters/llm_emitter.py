"""
LLM node emitter.
Emits AST statements that call an LLM (Ollama or DeepSeek) with system prompt
and user message, supporting tool calls, variable interpolation, function handles,
async execution, and streaming output.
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
             regular_schemas_map=None, voice_config=None) -> list:
        node_label = node.get("data", {}).get("label", "LLM")
        model = config.get("model", "ollama")
        ollama_model = config.get("ollamaModel", "mistral")
        deepseek_model = config.get("deepseekModel", "deepseek-chat")
        tool_configs = config.get("tools", {})
        static_system_prompt = config.get("systemPrompt", "")
        static_user_message = config.get("userMessage", "")
        async_mode = config.get("asyncMode", False)
        stream_output = config.get("streamOutput", False)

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

        # Step 4: Build the on_stdout lambda for streaming support
        _on_stdout_var = ast.IfExp(
            test=ast.Call(
                func=ast.Attribute(
                    value=ast.Name(id="_callbacks", ctx=ast.Load()),
                    attr="get",
                    ctx=ast.Load(),
                ),
                args=[ast.Constant("on_node_stdout")],
                keywords=[],
            ),
            body=ast.Lambda(
                args=ast.arguments(
                    posonlyargs=[],
                    args=[ast.arg(arg="line")],
                    kwonlyargs=[],
                    kw_defaults=[],
                    defaults=[],
                ),
                body=ast.Call(
                    func=ast.Subscript(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        slice=ast.Constant("on_node_stdout"),
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant(node_id),
                          ast.Name(id="line", ctx=ast.Load())],
                    keywords=[],
                ),
            ),
            orelse=ast.Constant(None),
        )

        # Step 4b: If voice_config is present, build the _on_tts lambda for TTS streaming
        # This uses a dedicated "on_node_tts" callback separate from on_node_stdout
        # to avoid threading issues between text output and TTS audio.
        _voice_config = voice_config or {}
        if _voice_config:
            # Assign voice_config as a runtime constant so the compiled script has it
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_voice_config", ctx=ast.Store())],
                    value=ast.Constant({
                        "ttsUrl": _voice_config.get("ttsUrl", ""),
                        "ttsApiKey": _voice_config.get("ttsApiKey", ""),
                        "ttsModel": _voice_config.get("ttsModel", "suno/bark"),
                        "ttsVoice": _voice_config.get("ttsVoice", "default"),
                    }),
                )
            )
                        # Build _on_tts lambda: reads from _callbacks["on_node_tts"] if available
            _on_tts_var = ast.IfExp(
                test=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("on_node_tts")],
                    keywords=[],
                ),
                body=ast.Lambda(
                    args=ast.arguments(
                        posonlyargs=[],
                        args=[ast.arg(arg="token")],
                        kwonlyargs=[],
                        kw_defaults=[],
                        defaults=[],
                    ),
                    body=ast.Call(
                        func=ast.Subscript(
                            value=ast.Name(id="_callbacks", ctx=ast.Load()),
                            slice=ast.Constant("on_node_tts"),
                            ctx=ast.Load(),
                        ),
                        args=[
                            ast.Constant(node_id),
                            ast.Name(id="token", ctx=ast.Load()),
                            ast.Constant(_voice_config.get("ttsModel", "")),
                            ast.Constant(_voice_config.get("ttsVoice", "")),
                        ],
                        keywords=[],
                    ),
                ),
                orelse=ast.Constant(None),
            )
        else:
            _voice_config = {}
            _on_tts_var = ast.Constant(None)
            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_voice_config", ctx=ast.Store())],
                    value=ast.Constant({}),
                )
            )

        # Step 5: Call the LLM (streaming, async, or sync)
        if stream_output:
            # Streaming mode: use _run_llm_stream generator with on_node_stdout callback
            if async_mode:
                # Async streaming: run in thread pool, stream via on_node_stdout,
                # return Future for final (output, error)
                stmts.append(
                    ast.Assign(
                        targets=[ast.Name(id="_llm_future", ctx=ast.Store())],
                        value=ast.Call(
                            func=ast.Name(id="_async_run_llm_stream", ctx=ast.Load()),
                            args=[
                                ast.Name(id="_model", ctx=ast.Load()),
                                ast.Name(id="_ollama_model", ctx=ast.Load()),
                                ast.Name(id="_deepseek_model", ctx=ast.Load()),
                                ast.Name(id="_static_system_prompt", ctx=ast.Load()),
                                ast.Name(id="_static_user_message", ctx=ast.Load()),
                                ast.Name(id="_tool_configs", ctx=ast.Load()),
                                ast.Name(id="_inputs", ctx=ast.Load()),
                                _on_stdout_var,
                            ],
                            keywords=[],
                        ),
                    )
                )
                outputs_dict = ast.Dict(
                    keys=[ast.Constant("output")],
                    values=[ast.Name(id="_llm_future", ctx=ast.Load())],
                )
                error_expr = ast.Constant(None)
            else:
                # Sync streaming: consume the generator to stream tokens via callback,
                # collect final (output, error) tuple.
                # The generator yields tokens (sent via on_node_stdout),
                # and the final value is (output, error).
                stmts.append(
                    ast.Assign(
                        targets=[ast.Name(id="_llm_stream_gen", ctx=ast.Store())],
                        value=ast.Call(
                            func=ast.Name(id="_run_llm_stream", ctx=ast.Load()),
                            args=[
                                ast.Name(id="_model", ctx=ast.Load()),
                                ast.Name(id="_ollama_model", ctx=ast.Load()),
                                ast.Name(id="_deepseek_model", ctx=ast.Load()),
                                ast.Name(id="_static_system_prompt", ctx=ast.Load()),
                                ast.Name(id="_static_user_message", ctx=ast.Load()),
                                ast.Name(id="_tool_configs", ctx=ast.Load()),
                                ast.Name(id="_inputs", ctx=ast.Load()),
                                _on_stdout_var,
                            ],
                            keywords=[],
                        ),
                    )
                )
                # If voice_config is present, wrap the generator with TTS handler
                # so each token is also sent to TTS as it streams.
                # The _tts_stream_handler consumes the generator's tokens,
                # calling TTS for each one, and returns all collected tokens.
                if voice_config:
                    # Wrap the stream generator with TTS handler:
                    # _tts_stream_handler runs through the generator, dispatching
                    # tokens to _on_tts callback (frontend-side TTS) or HTTP POST.
                    # Returns list of tokens for downstream consumption.
                    stmts.append(
                        ast.Assign(
                            targets=[ast.Name(id="_llm_tts_tokens", ctx=ast.Store())],
                            value=ast.Call(
                                func=ast.Name(id="_tts_stream_handler", ctx=ast.Load()),
                                args=[
                                    ast.Name(id="_llm_stream_gen", ctx=ast.Load()),
                                    ast.Name(id="_voice_config", ctx=ast.Load()),
                                    _on_tts_var,
                                ],
                                keywords=[],
                            ),
                        )
                    )
                    # Reconstruct the full output from collected tokens
                    stmts.append(
                        ast.Assign(
                            targets=[ast.Name(id="_llm_output", ctx=ast.Store())],
                            value=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Constant(""),
                                    attr="join",
                                    ctx=ast.Load(),
                                ),
                                args=[ast.Name(id="_llm_tts_tokens", ctx=ast.Load())],
                                keywords=[],
                            ),
                        )
                    )
                    stmts.append(
                        ast.Assign(
                            targets=[ast.Name(id="_llm_error", ctx=ast.Store())],
                            value=ast.Constant(None),
                        )
                    )
                else:
                    # No voice config: consume normally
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
                                func=ast.Name(id="_consume_stream", ctx=ast.Load()),
                                args=[ast.Name(id="_llm_stream_gen", ctx=ast.Load())],
                                keywords=[],
                            ),
                        )
                    )
                outputs_dict = ast.Dict(
                    keys=[ast.Constant("output")],
                    values=[ast.Name(id="_llm_output", ctx=ast.Load())],
                )
                error_expr = ast.Name(id="_llm_error", ctx=ast.Load())
        elif async_mode:
            # Async mode (non-streaming): store the Future in result directly.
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
            error_expr = ast.Constant(None)
        else:
            # Sync mode (non-streaming)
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

        # Step 6: Store result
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

