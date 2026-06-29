"""
LLM node emitter.
Emits AST statements that call an LLM (Ollama or DeepSeek) with system prompt
and user message, supporting tool calls, variable interpolation, function handles,
async execution, and streaming output.
"""

import ast
from .base import BaseEmitter
from .context import EmitContext
from ..compiler_helpers.ast_builder import (
    assign, call, subsc, dict_lit, name, constant,
    lambda_def, getattr_chain,
)
from ..utils.emitter_utils import (
    resolve_inputs_stmts,
    make_result_dict,
    store_result,
    on_node_result_call,
)
from ..utils.emitter_fn_deps import emit_fn_dependency_block


class LlmEmitter(BaseEmitter):
    node_type = "llmNode"

    def emit(self, ctx: EmitContext) -> list:
        node_label = ctx.node.get("data", {}).get("label", "LLM")
        model = ctx.config.get("model", "ollama")
        ollama_model = ctx.config.get("ollamaModel", "mistral")
        deepseek_model = ctx.config.get("deepseekModel", "deepseek-chat")
        tool_configs = ctx.config.get("tools", {})
        output_format = ctx.config.get("outputFormat", None)
        static_system_prompt = ctx.config.get("systemPrompt", "")
        static_user_message = ctx.config.get("userMessage", "")
        async_mode = ctx.config.get("asyncMode", False)
        stream_output = ctx.config.get("streamOutput", False)

        stmts = []

        # Step 1: Resolve regular inputs
        stmts.extend(resolve_inputs_stmts(ctx.node_id, ctx.inputs_schema))

        # Step 2: If this node has function handles, emit inline upstream execution
        if ctx.function_handles:
            for source_id, fn_name, is_async in ctx.function_handles:
                fn_stmts = emit_fn_dependency_block(
                    source_id, fn_name, is_async,
                    ctx.node_map, ctx.fn_schemas_map, ctx.async_output_map,
                    function_handle_map=ctx.function_handle_map,
                )
                stmts.extend(fn_stmts)

        # Step 3: Set config variables
        for var_name, var_val in [
            ("_model", model),
            ("_ollama_model", ollama_model),
            ("_deepseek_model", deepseek_model),
            ("_static_system_prompt", static_system_prompt),
            ("_static_user_message", static_user_message),
            ("_tool_configs", tool_configs),
            ("_output_format", output_format),
        ]:
            stmts.append(assign(var_name, constant(var_val)))

        # Step 4: Build the on_stdout lambda for streaming support
        _on_stdout_var = ast.IfExp(
            test=call(getattr_chain("_callbacks", "get"), constant("on_node_stdout")),
            body=lambda_def(["line"], call(
                subsc("_callbacks", "on_node_stdout"),
                constant(ctx.node_id), name("line"),
            )),
            orelse=constant(None),
        )

        # Step 4b: If voice_config is present, build the _on_tts lambda for TTS streaming
        # This uses a dedicated "on_node_tts" callback separate from on_node_stdout
        # to avoid threading issues between text output and TTS audio.
        _voice_config = ctx.voice_config or {}
        if _voice_config:
            # Assign voice_config as a runtime constant so the compiled script has it
            stmts.append(assign("_voice_config", dict_lit({
                "ttsUrl": _voice_config.get("ttsUrl", ""),
                "ttsApiKey": _voice_config.get("ttsApiKey", ""),
                "ttsModel": _voice_config.get("ttsModel", "suno/bark"),
                "ttsVoice": _voice_config.get("ttsVoice", "default"),
            })))
            # Build _on_tts lambda: reads from _callbacks["on_node_tts"] if available
            _on_tts_var = ast.IfExp(
                test=call(getattr_chain("_callbacks", "get"), constant("on_node_tts")),
                body=lambda_def(["token"], call(
                    subsc("_callbacks", "on_node_tts"),
                    constant(ctx.node_id), name("token"),
                    constant(_voice_config.get("ttsModel", "")),
                    constant(_voice_config.get("ttsVoice", "")),
                )),
                orelse=constant(None),
            )
        else:
            _on_tts_var = constant(None)
            stmts.append(assign("_voice_config", constant({})))

        # Step 5: Call the LLM (streaming, async, or sync)
        if stream_output:
            # Streaming mode: use _run_llm_stream generator with on_node_stdout callback
            if async_mode:
                stmts.append(assign("_llm_future", call(
                    "_async_run_llm_stream",
                    name("_model"), name("_ollama_model"), name("_deepseek_model"),
                    name("_static_system_prompt"), name("_static_user_message"),
                    name("_tool_configs"), name("_inputs"),
                    _on_stdout_var, name("_output_format"),
                )))
                outputs_dict = dict_lit({"output": name("_llm_future")})
                error_expr = constant(None)
            else:
                # Sync streaming: consume the generator to stream tokens via callback,
                # collect final (output, error) tuple.
                # The generator yields tokens (sent via on_node_stdout),
                # and the final value is (output, error).
                stmts.append(assign("_llm_stream_gen", call(
                    "_run_llm_stream",
                    name("_model"), name("_ollama_model"), name("_deepseek_model"),
                    name("_static_system_prompt"), name("_static_user_message"),
                    name("_tool_configs"), name("_inputs"),
                    _on_stdout_var, name("_output_format"),
                )))
                # If voice_config is present, wrap the generator with TTS handler
                # so each token is also sent to TTS as it streams.
                # The _tts_stream_handler consumes the generator's tokens,
                # calling TTS for each one, and returns all collected tokens.
                if _voice_config:
                    stmts.append(assign(
                        ["_llm_tts_tokens", "_llm_output", "_llm_error"],
                        call("_tts_stream_handler",
                             name("_llm_stream_gen"), name("_voice_config"), _on_tts_var),
                        unpack=True,
                    ))
                else:
                    stmts.append(assign(
                        ["_llm_output", "_llm_error"],
                        call("_consume_stream", name("_llm_stream_gen")),
                        unpack=True,
                    ))
                outputs_dict = dict_lit({"output": name("_llm_output")})
                error_expr = name("_llm_error")
        elif async_mode:
            stmts.append(assign("_llm_future", call(
                "_async_run_llm",
                name("_model"), name("_ollama_model"), name("_deepseek_model"),
                name("_static_system_prompt"), name("_static_user_message"),
                name("_tool_configs"), name("_inputs"),
                name("_output_format"),
            )))
            outputs_dict = dict_lit({"output": name("_llm_future")})
            error_expr = constant(None)
        else:
            stmts.append(assign(
                ["_llm_output", "_llm_error"],
                call("_run_llm",
                     name("_model"), name("_ollama_model"), name("_deepseek_model"),
                     name("_static_system_prompt"), name("_static_user_message"),
                     name("_tool_configs"), name("_inputs"),
                     name("_output_format")),
                unpack=True,
            ))
            outputs_dict = dict_lit({"output": name("_llm_output")})
            error_expr = name("_llm_error")

        # Step 6: Store result
        log_response = name("_llm_future") if async_mode else name("_llm_output")
        result_dict = make_result_dict(
            ctx.node_id, "llmNode", node_label,
            outputs_expr=outputs_dict,
            log_expr=dict_lit({
                "model": name("_model"),
                "prompt": "(built at runtime)",
                "response": log_response,
            }),
            error_expr=error_expr,
        )
        stmts.append(store_result(ctx.node_id, result_dict))
        stmts.append(on_node_result_call(ctx.node_id))

        return stmts

