"""
LLM helper functions — embedded into compiled pipeline scripts.

Provides Ollama and DeepSeek API calling with tool support,
message building with variable interpolation.
Also provides async execution support via concurrent.futures
and streaming support via the on_node_stdout callback.
"""

import os as _os
import json as _json
import re as _re
import string as _string
import httpx as _httpx
import concurrent.futures as _futures

_OLLAMA_BASE = _os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
_DEEPSEEK_API_KEY = _os.getenv("DEEPSEEK_API_KEY", "")
_DEEPSEEK_BASE = "https://api.deepseek.com"


def _interpolate(template, variables):
    """Replace {varname} placeholders with values from variables dict."""
    if not variables:
        return template

    def _replace_braces(match):
        return "${" + match.group(1) + "}"

    template_converted = _re.sub(r'\{(\w+)\}', _replace_braces, template)
    try:
        t = _string.Template(template_converted)
        safe_vars = {k: str(v) for k, v in variables.items() if v is not None}
        return t.safe_substitute(safe_vars)
    except Exception:
        return template


def _execute_tool_calls(content, tool_configs):
    """Parse LLM response for tool call patterns and execute them."""
    results = []
    pattern = r'\[(\w+):\s*(.*?)\]'
    for match in _re.finditer(pattern, content, _re.IGNORECASE):
        tool_name = match.group(1).lower()
        args = match.group(2).strip()
        tool_cfg = tool_configs.get(tool_name, {})
        if tool_cfg.get("enabled", True):
            result = ""
            if tool_name == "calculator":
                try:
                    result = str(eval(args, {"__builtins__": {}}, {}))
                except Exception as e:
                    result = f"Error: {e}"
            elif tool_name == "web_search":
                result = f"[Web search for '{args}' -- requires search API key]"
            else:
                result = f"Unknown tool: {tool_name}"
            results.append({"name": tool_name, "args": args, "result": result})
    return results


def _call_ollama(messages, model, tool_configs):
    """Call Ollama API and return (output, error)."""
    url = f"{_OLLAMA_BASE}/api/chat"
    try:
        resp = _httpx.post(
            url,
            json={"model": model, "messages": messages, "stream": False},
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data.get("message", {}).get("content", _json.dumps(data))
        # Check for tool calls
        tool_results = _execute_tool_calls(content, tool_configs)
        if tool_results:
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "system",
                    "content": "Tool results:\n"
                    + "\n".join(f"{t['name']}: {t['result']}" for t in tool_results)
                    + "\n\nBased on these results, provide your final answer.",
                }
            )
            resp2 = _httpx.post(
                url,
                json={"model": model, "messages": messages, "stream": False},
                timeout=120,
            )
            resp2.raise_for_status()
            data2 = resp2.json()
            content = data2.get("message", {}).get("content", _json.dumps(data2))
        return content, None
    except Exception as e:
        return "", str(e)


def _call_deepseek(messages, model, tool_configs):
    """Call DeepSeek API and return (output, error)."""
    if not _DEEPSEEK_API_KEY:
        return "", "DEEPSEEK_API_KEY not configured"
    url = f"{_DEEPSEEK_BASE}/v1/chat/completions"
    try:
        resp = _httpx.post(
            url,
            json={"model": model, "messages": messages, "stream": False},
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {_DEEPSEEK_API_KEY}",
            },
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", _json.dumps(data))
        )
        tool_results = _execute_tool_calls(content, tool_configs)
        if tool_results:
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "system",
                    "content": "Tool results:\n"
                    + "\n".join(f"{t['name']}: {t['result']}" for t in tool_results)
                    + "\n\nBased on these results, provide your final answer.",
                }
            )
            resp2 = _httpx.post(
                url,
                json={"model": model, "messages": messages, "stream": False},
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {_DEEPSEEK_API_KEY}",
                },
                timeout=120,
            )
            resp2.raise_for_status()
            data2 = resp2.json()
            content = (
                data2.get("choices", [{}])[0]
                .get("message", {})
                .get("content", _json.dumps(data2))
            )
        return content, None
    except Exception as e:
        return "", str(e)


def _run_llm(
    model,
    ollama_model,
    deepseek_model,
    static_system_prompt,
    static_user_message,
    tool_configs,
    inputs,
):
    """Build messages and call the appropriate LLM provider. Returns (output, error)."""
    _system_parts = []
    if static_system_prompt:
        _filled_prompt = _interpolate(static_system_prompt, inputs)
        _system_parts.append(_filled_prompt)
    _wired_system = inputs.get("system_prompt")
    if _wired_system:
        _system_parts.append(str(_wired_system))
    if isinstance(tool_configs, dict):
        for _tool_name, _tool_cfg in tool_configs.items():
            if _tool_cfg.get("enabled", True) and _tool_cfg.get("prompt"):
                _system_parts.append(
                    f"\n### Tool: {_tool_name}\n{_tool_cfg['prompt']}"
                )
    _messages = []
    if _system_parts:
        _messages.append({"role": "system", "content": "\n".join(_system_parts)})
    _user_content = static_user_message or inputs.get("user_message")
    if _user_content:
        _messages.append({"role": "user", "content": str(_user_content)})
    if not _messages:
        _messages.append({"role": "user", "content": "Continue"})
    if model == "deepseek":
        return _call_deepseek(_messages, deepseek_model, tool_configs)
    return _call_ollama(_messages, ollama_model, tool_configs)


def _run_llm_stream(
    model,
    ollama_model,
    deepseek_model,
    static_system_prompt,
    static_user_message,
    tool_configs,
    inputs,
    _on_stdout=None,
):
    """
    Call the appropriate LLM provider with streaming token output.
    Yields tokens as they arrive from the API.
    
    For each token, if _on_stdout callback is provided, it is called with the token.
    After streaming completes, yields a final (output, error) tuple.
    
    Yields:
        str tokens as they arrive from the API
    Finally yields:
        (output: str, error: str or None)
    """
    _system_parts = []
    if static_system_prompt:
        _filled_prompt = _interpolate(static_system_prompt, inputs)
        _system_parts.append(_filled_prompt)
    _wired_system = inputs.get("system_prompt")
    if _wired_system:
        _system_parts.append(str(_wired_system))
    if isinstance(tool_configs, dict):
        for _tool_name, _tool_cfg in tool_configs.items():
            if _tool_cfg.get("enabled", True) and _tool_cfg.get("prompt"):
                _system_parts.append(
                    f"\n### Tool: {_tool_name}\n{_tool_cfg['prompt']}"
                )
    _messages = []
    if _system_parts:
        _messages.append({"role": "system", "content": "\n".join(_system_parts)})
    _user_content = static_user_message or inputs.get("user_message")
    if _user_content:
        _messages.append({"role": "user", "content": str(_user_content)})
    if not _messages:
        _messages.append({"role": "user", "content": "Continue"})

    _all_content = []
    if model == "deepseek":
        yield from _call_deepseek_stream(_messages, deepseek_model, tool_configs, _all_content, _on_stdout)
    else:
        yield from _call_ollama_stream(_messages, ollama_model, tool_configs, _all_content, _on_stdout)


def _call_ollama_stream(messages, model, tool_configs, content_buffer, _on_stdout=None):
    """Call Ollama API with streaming. Yields tokens and stores them in content_buffer."""
    _error = None
    _full_content = ""
    try:
        with _httpx.Client(timeout=120) as _client:
            with _client.stream(
                "POST",
                f"{_OLLAMA_BASE}/api/chat",
                json={"model": model, "messages": messages, "stream": True},
            ) as _resp:
                _resp.raise_for_status()
                for _line in _resp.iter_lines():
                    if not _line:
                        continue
                    try:
                        _data = _json.loads(_line)
                    except _json.JSONDecodeError:
                        continue
                    if "message" in _data and "content" in _data["message"]:
                        _token = _data["message"]["content"]
                        _full_content += _token
                        if _on_stdout:
                            _on_stdout(_token)
                        yield _token
                    if _data.get("done", False):
                        break
    except Exception as _e:
        _error = str(_e)
    
    content_buffer.append(_full_content)
    
    # Check for tool calls and do second pass if needed
    _tool_results = _execute_tool_calls(_full_content, tool_configs)
    if _tool_results:
        _tool_msg = f"\n\n[Tool calls detected: {[t['name'] for t in _tool_results]}]\nExecuting tools and generating final answer...\n\n"
        if _on_stdout:
            _on_stdout(_tool_msg)
        yield _tool_msg
        messages.append({"role": "assistant", "content": _full_content})
        messages.append({
            "role": "system",
            "content": "Tool results:\n"
            + "\n".join(f"{t['name']}: {t['result']}" for t in _tool_results)
            + "\n\nBased on these results, provide your final answer.",
        })
        try:
            with _httpx.Client(timeout=120) as _client2:
                with _client2.stream(
                    "POST",
                    f"{_OLLAMA_BASE}/api/chat",
                    json={"model": model, "messages": messages, "stream": True},
                ) as _resp2:
                    _resp2.raise_for_status()
                    _tool_full_content = ""
                    for _line in _resp2.iter_lines():
                        if not _line:
                            continue
                        try:
                            _data = _json.loads(_line)
                        except _json.JSONDecodeError:
                            continue
                        if "message" in _data and "content" in _data["message"]:
                            _token = _data["message"]["content"]
                            _tool_full_content += _token
                            if _on_stdout:
                                _on_stdout(_token)
                            yield _token
                        if _data.get("done", False):
                            break
            content_buffer.append(_tool_full_content)
        except Exception as _e:
            _error = str(_e)
    
    yield (_full_content, _error)


def _call_deepseek_stream(messages, model, tool_configs, content_buffer, _on_stdout=None):
    """Call DeepSeek API with streaming. Yields tokens and stores them in content_buffer."""
    _error = None
    _full_content = ""
    if not _DEEPSEEK_API_KEY:
        _err_msg = "[Error: DEEPSEEK_API_KEY not configured]"
        if _on_stdout:
            _on_stdout(_err_msg)
        yield (_err_msg, "DEEPSEEK_API_KEY not configured")
        return
    
    try:
        with _httpx.Client(timeout=120) as _client:
            with _client.stream(
                "POST",
                f"{_DEEPSEEK_BASE}/v1/chat/completions",
                json={"model": model, "messages": messages, "stream": True},
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {_DEEPSEEK_API_KEY}",
                },
            ) as _resp:
                _resp.raise_for_status()
                for _line in _resp.iter_lines():
                    if not _line:
                        continue
                    if _line.startswith("data: "):
                        _data_str = _line[6:]
                        if _data_str.strip() == "[DONE]":
                            break
                        try:
                            _data = _json.loads(_data_str)
                        except _json.JSONDecodeError:
                            continue
                        _choice = _data.get("choices", [{}])[0]
                        _delta = _choice.get("delta", {})
                        _token = _delta.get("content", "")
                        if _token:
                            _full_content += _token
                            if _on_stdout:
                                _on_stdout(_token)
                            yield _token
    except Exception as _e:
        _error = str(_e)
    
    content_buffer.append(_full_content)
    
    # Check for tool calls
    _tool_results = _execute_tool_calls(_full_content, tool_configs)
    if _tool_results:
        _tool_msg = f"\n\n[Tool calls detected: {[t['name'] for t in _tool_results]}]\nExecuting tools and generating final answer...\n\n"
        if _on_stdout:
            _on_stdout(_tool_msg)
        yield _tool_msg
        messages.append({"role": "assistant", "content": _full_content})
        messages.append({
            "role": "system",
            "content": "Tool results:\n"
            + "\n".join(f"{t['name']}: {t['result']}" for t in _tool_results)
            + "\n\nBased on these results, provide your final answer.",
        })
        try:
            with _httpx.Client(timeout=120) as _client2:
                with _client2.stream(
                    "POST",
                    f"{_DEEPSEEK_BASE}/v1/chat/completions",
                    json={"model": model, "messages": messages, "stream": True},
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {_DEEPSEEK_API_KEY}",
                    },
                ) as _resp2:
                    _resp2.raise_for_status()
                    _tool_full_content = ""
                    for _line in _resp2.iter_lines():
                        if not _line:
                            continue
                        if _line.startswith("data: "):
                            _data_str = _line[6:]
                            if _data_str.strip() == "[DONE]":
                                break
                            try:
                                _data = _json.loads(_data_str)
                            except _json.JSONDecodeError:
                                continue
                            _choice = _data.get("choices", [{}])[0]
                            _delta = _choice.get("delta", {})
                            _token = _delta.get("content", "")
                            if _token:
                                _tool_full_content += _token
                                if _on_stdout:
                                    _on_stdout(_token)
                                yield _token
            content_buffer.append(_tool_full_content)
        except Exception as _e:
            _error = str(_e)
    
    yield (_full_content, _error)


def _consume_stream(_gen):
    """
    Consume a generator that yields tokens (strings) and ends with a (output, error) tuple.
    Tokens are dispatched via the _on_stdout callback embedded in the generator side-effect.
    Returns the final (output, error) tuple.
    """
    _final = ("", None)
    for _item in _gen:
        if isinstance(_item, tuple):
            _final = _item
    return _final


def _async_run_llm_stream(
    model,
    ollama_model,
    deepseek_model,
    static_system_prompt,
    static_user_message,
    tool_configs,
    inputs,
    _on_stdout=None,
):
    """
    Execute _run_llm_stream in a thread pool Future for async operation.
    Returns a concurrent.futures.Future resolving to (output, error).
    """
    _executor = _futures.ThreadPoolExecutor(max_workers=1)
    _future = _executor.submit(
        _consume_stream,
        _run_llm_stream(
            model,
            ollama_model,
            deepseek_model,
            static_system_prompt,
            static_user_message,
            tool_configs,
            inputs,
            _on_stdout,
        ),
    )
    return _future


def _async_run_llm(
    model,
    ollama_model,
    deepseek_model,
    static_system_prompt,
    static_user_message,
    tool_configs,
    inputs,
):
    """
    Execute _run_llm in a thread pool Future for async operation.
    Returns a concurrent.futures.Future resolving to (output, error).
    """
    _executor = _futures.ThreadPoolExecutor(max_workers=1)
    _future = _executor.submit(
        _run_llm,
        model,
        ollama_model,
        deepseek_model,
        static_system_prompt,
        static_user_message,
        tool_configs,
        inputs,
    )
    return _future


def _resolve_async_llm_output(outputs_dict):
    """
    Resolve any Future values from async LLM calls in an outputs dict.
    For LLM results, the Future resolves to (output, error) tuple.
    """
    _resolved = {}
    for _key, _val in outputs_dict.items():
        if isinstance(_val, _futures.Future):
            _llm_output, _llm_error = _val.result()
            _resolved[_key] = _llm_output
        else:
            _resolved[_key] = _val
    return _resolved


# ── TTS (Text-to-Speech) Helpers ──────────────────────────────────────────

def _call_tts(token, voice_config):
    """
    Send a single text token to the configured TTS API for live audio playback.
    
    Uses a dedicated _on_tts callback from _callbacks if available (preferred),
    otherwise falls back to a direct HTTP POST to the TTS endpoint.
    
    The _on_tts callback receives (node_id, token) and is intended for
    frontend-side TTS playback, keeping the audio stream separate from
    the stdout text stream to avoid threading issues.
    
    Args:
        token: The text string to send to TTS
        voice_config: dict with ttsUrl, ttsApiKey, ttsModel, ttsVoice
    
    Returns:
        True if the TTS call was dispatched, False if skipped or errored
    """
    if not token or not token.strip():
        return False
    if not voice_config or not voice_config.get("ttsUrl", "").strip():
        return False
    
    _tts_url = voice_config.get("ttsUrl", "").strip()
    _headers = {"Content-Type": "application/json"}
    _api_key = voice_config.get("ttsApiKey", "").strip()
    if _api_key:
        _headers["Authorization"] = f"Bearer {_api_key}"
    
    _payload = {
        "input": token,
        "model": voice_config.get("ttsModel", "suno/bark"),
        "voice": voice_config.get("ttsVoice", "default"),
    }
    
    try:
        with _httpx.Client(timeout=30) as _client:
            _resp = _client.post(
                _tts_url,
                json=_payload,
                headers=_headers,
            )
            _resp.raise_for_status()
            return True
    except Exception:
        # TTS errors are non-fatal — don't interrupt the LLM stream
        return False


def _tts_stream_handler(tokens_iterable, voice_config, _on_tts=None):
    """
    Consume an iterable/iterator of tokens, calling TTS for each non-empty token.
    
    Buffers tokens until a sentence boundary (., !, ?, \\n) or a natural pause,
    then sends the complete sentence to TTS via the _on_tts callback.
    This avoids fragmenting speech into isolated words/syllables.
    
    Designed to be used as a side-effect alongside LLM streaming. Each buffered
    sentence is sent to TTS via either:
      1. The _on_tts callback (preferred) — delegates TTS to frontend/separate thread
      2. Direct HTTP POST to the TTS endpoint (fallback when no callback available)
    
    Args:
        tokens_iterable: An iterable that yields token strings
        voice_config: TTS config dict (or None/empty to skip TTS entirely)
        _on_tts: Optional callback function (node_id, token) for frontend-side TTS
    
    Returns:
        list of all collected tokens (for downstream use)
    """
    import re as _re
    
    _collected = []
    _sentence_buffer = ""
    _flush_pending = False
    _max_buffer_chars = 500  # Safety limit: flush if buffer exceeds this
    
    if not voice_config or not voice_config.get("ttsUrl", "").strip():
        # No TTS configured — just consume tokens and return
        for _token in tokens_iterable:
            if isinstance(_token, str):
                _collected.append(_token)
        return _collected
    
    for _token in tokens_iterable:
        if isinstance(_token, str):
            _collected.append(_token)
            _sentence_buffer += _token
            
            if _token == '\n':
                # Newline always ends a sentence — flush now
                _clean = _sentence_buffer.strip()
                if _clean:
                    if _on_tts:
                        _on_tts(_clean)
                    else:
                        _call_tts(_clean, voice_config)
                _sentence_buffer = ""
                _flush_pending = False
            elif _re.search(r'[.!?]', _token):
                # Punctuation encountered — mark that a flush should happen
                # when the NEXT token is a space/newline/end.
                # This handles "!!!!" correctly: only the LAST ! before a
                # space triggers the flush.
                _flush_pending = True
            elif _flush_pending and _token == ' ':
                # Space after punctuation = end of sentence.
                # Extract everything up to and including the last punctuation,
                # send it to TTS, and keep any remaining text for the next sentence.
                _match = _re.search(r'^(.+[.!?])\s', _sentence_buffer)
                if _match:
                    _sentence = _match.group(1).strip()
                    if _sentence:
                        if _on_tts:
                            _on_tts(_sentence)
                        else:
                            _call_tts(_sentence, voice_config)
                    # Keep text after the punctuation+space for next sentence
                    _sentence_buffer = _sentence_buffer[len(_match.group(1)) + 1:]
                _flush_pending = False
            else:
                _flush_pending = False
            
            # Safety: flush if buffer gets too long without a sentence boundary
            if len(_sentence_buffer) > _max_buffer_chars:
                _clean = _sentence_buffer.strip()
                if _clean:
                    if _on_tts:
                        _on_tts(_clean)
                    else:
                        _call_tts(_clean, voice_config)
                _sentence_buffer = ""
    
    # End of stream — flush whatever is left
    if _sentence_buffer.strip():
        _clean = _sentence_buffer.strip()
        if _clean:
            if _on_tts:
                _on_tts(_clean)
            else:
                _call_tts(_clean, voice_config)
    
    return _collected
