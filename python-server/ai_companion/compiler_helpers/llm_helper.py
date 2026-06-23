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

# Sentinel marker emitted between phase 1 (natural language) and phase 2 (structured JSON).
# The _tts_stream_handler detects this and stops sending to TTS.
_STRUCTURED_OUTPUT_MARKER = ("__structured_output__",)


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


def _build_messages(static_system_prompt, static_user_message, inputs):
    """Build the messages list from config and inputs. Shared by all call paths."""
    _system_parts = []
    if static_system_prompt:
        _filled_prompt = _interpolate(static_system_prompt, inputs)
        _system_parts.append(_filled_prompt)
    _wired_system = inputs.get("system_prompt")
    if _wired_system:
        _system_parts.append(str(_wired_system))
    _messages = []
    if _system_parts:
        _messages.append({"role": "system", "content": "\n".join(_system_parts)})
    _user_content = static_user_message or inputs.get("user_message")
    if _user_content:
        _messages.append({"role": "user", "content": str(_user_content)})
    if not _messages:
        _messages.append({"role": "user", "content": "Continue"})
    return _messages


# ── Non-Streaming API Calls ──────────────────────────────────────────

def _call_ollama(messages, model, output_format=None):
    """Call Ollama API and return (output, error)."""
    url = f"{_OLLAMA_BASE}/api/chat"
    try:
        _payload = {"model": model, "messages": messages, "stream": False}
        if output_format is not None:
            _payload["format"] = output_format
        resp = _httpx.post(url, json=_payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        content = data.get("message", {}).get("content", _json.dumps(data))
        return content, None
    except Exception as e:
        return "", str(e)


def _call_deepseek(messages, model, output_format=None):
    """Call DeepSeek API and return (output, error)."""
    if not _DEEPSEEK_API_KEY:
        return "", "DEEPSEEK_API_KEY not configured"
    url = f"{_DEEPSEEK_BASE}/v1/chat/completions"
    try:
        _payload = {"model": model, "messages": messages, "stream": False}
        if output_format is not None:
            _payload["response_format"] = {"type": "json_object"}
        resp = _httpx.post(
            url,
            json=_payload,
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
    output_format=None,
):
    """
    Build messages and call the appropriate LLM provider.
    
    When output_format is set:
      - Call 1: No format constraint (natural language reasoning)
      - Call 2: With format constraint (structured JSON output)
      Returns (json_output, error) — the output from call 2.
    
    When output_format is not set:
      - Single call, returns (natural_language_output, error)
    """
    _messages = _build_messages(static_system_prompt, static_user_message, inputs)

    if output_format is not None:
        # Phase 1: natural language reasoning (no format)
        _phase1_messages = [m.copy() for m in _messages]
        if model == "deepseek":
            _phase1_content, _error = _call_deepseek(_phase1_messages, deepseek_model)
        else:
            _phase1_content, _error = _call_ollama(_phase1_messages, ollama_model)
        if _error:
            return ("", _error)

                # Phase 2: structured JSON output (with format)
        _schema_str = _json.dumps(output_format, indent=2) if isinstance(output_format, dict) else str(output_format)
        _messages.append({"role": "assistant", "content": _phase1_content})
        _messages.append({
            "role": "system",
            "content": f"Based on your reasoning above, provide the structured output as requested. The response must be a JSON object matching this schema:\n{_schema_str}",
        })
        if model == "deepseek":
            _phase2_content, _error = _call_deepseek(_messages, deepseek_model, output_format)
        else:
            _phase2_content, _error = _call_ollama(_messages, ollama_model, output_format)
        return (_extract_json(_phase2_content), _error)
    else:
        # Single call: no format constraint
        if model == "deepseek":
            return _call_deepseek(_messages, deepseek_model)
        return _call_ollama(_messages, ollama_model)


def _run_llm_stream(
    model,
    ollama_model,
    deepseek_model,
    static_system_prompt,
    static_user_message,
    tool_configs,
    inputs,
    _on_stdout=None,
    output_format=None,
):
    """
    Call the appropriate LLM provider with streaming token output.
    
    When output_format is set:
      - Phase 1: No format constraint (natural language reasoning) -> stdout + TTS
      - Phase 2: With format constraint (structured JSON) -> stdout only
      - Yields _STRUCTURED_OUTPUT_MARKER between phases so TTS handler can stop
      - Final (output, error) contains the JSON from phase 2
    
    When output_format is not set:
      - Single call, behaves as before (returns natural language)
    
    Yields:
        str tokens as they arrive from the API
        ("__structured_output__",) sentinel between phases (when output_format set)
    Finally yields:
        (output: str, error: str or None)
    """
    _messages = _build_messages(static_system_prompt, static_user_message, inputs)
    _all_content = [""]  # mutable container
    if model == "deepseek":
        yield from _call_deepseek_stream(_messages, deepseek_model, output_format, _all_content, _on_stdout)
    else:
        yield from _call_ollama_stream(_messages, ollama_model, output_format, _all_content, _on_stdout)


def _stream_ollama(messages, model, output_format, content_buffer, _on_stdout=None):
    """Stream from Ollama. Yields tokens. Sets content_buffer[0] on completion."""
    _full_content = ""
    try:
        _payload = {"model": model, "messages": messages, "stream": True}
        if output_format is not None:
            _payload["format"] = output_format
        with _httpx.Client(timeout=120) as _client:
            with _client.stream("POST", f"{_OLLAMA_BASE}/api/chat", json=_payload) as _resp:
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
        pass
    content_buffer[0] = _full_content


def _call_ollama_stream(messages, model, output_format, content_buffer, _on_stdout=None):
    """
    Call Ollama API with streaming. Two-phase when output_format is set.
    
    Phase 1 (no format): Natural language reasoning -> stdout + TTS
    Phase 2 (with format): Structured JSON -> stdout only
    
    Yields tokens from both phases, with _STRUCTURED_OUTPUT_MARKER between them.
    Finally yields (final_output, error) tuple.
    """
    # Phase 1: natural language reasoning (no format)
    if output_format is not None:
        _phase1_buffer = [""]
        yield from _stream_ollama(messages, model, None, _phase1_buffer, _on_stdout)
        _phase1_content = _phase1_buffer[0]
        # Yield a sentinel BEFORE phase 2 tokens so TTS handler stops
        yield _STRUCTURED_OUTPUT_MARKER

        # Phase 2: structured JSON (with format)
        _phase2_buffer = [""]
        messages=[]
        _schema_str = _json.dumps(output_format, indent=2) if isinstance(output_format, dict) else str(output_format)
        messages.append({"role": "assistant", "content": _phase1_content})
        
        
        messages.append({
            "role": "system",
            "content": f"Based on your reasoning above, provide the structured output as requested.\nEXAMPLE JSON OUTPUT:\n{_schema_str}.",
        })
        
        # Now stream phase 2 with format
        yield from _stream_ollama(messages, model, output_format, _phase2_buffer, _on_stdout)
        # Extract only the JSON portion for the output handle
        content_buffer[0] = _extract_json(_phase2_buffer[0])
        print("EXTRACTED JSON: ", content_buffer[0])
        yield (content_buffer[0], None)
    else:
        # No output format: single phase
        yield from _stream_ollama(messages, model, None, content_buffer, _on_stdout)
        yield (content_buffer[0], None)


def _stream_deepseek(messages, model, output_format, content_buffer, _on_stdout=None):
    """Stream from DeepSeek. Yields tokens. Sets content_buffer[0] on completion."""
    _full_content = ""
    if not _DEEPSEEK_API_KEY:
        _err_msg = "[Error: DEEPSEEK_API_KEY not configured]"
        if _on_stdout:
            _on_stdout(_err_msg)
        content_buffer[0] = _err_msg
        return

    try:
        _payload = {"model": model, "messages": messages, "stream": True}
        if output_format is not None:
            _payload["response_format"] = {"type": "json_object"}
        with _httpx.Client(timeout=120) as _client:
            with _client.stream(
                "POST",
                f"{_DEEPSEEK_BASE}/v1/chat/completions",
                json=_payload,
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
        pass
    content_buffer[0] = _full_content


def _call_deepseek_stream(messages, model, output_format, content_buffer, _on_stdout=None):
    """
    Call DeepSeek API with streaming. Two-phase when output_format is set.
    
    Phase 1 (no format): Natural language reasoning -> stdout + TTS
    Phase 2 (with format): Structured JSON -> stdout only
    
    Yields tokens from both phases, with _STRUCTURED_OUTPUT_MARKER between them.
    Finally yields (final_output, error) tuple.
    """
    if not _DEEPSEEK_API_KEY:
        _err_msg = "[Error: DEEPSEEK_API_KEY not configured]"
        if _on_stdout:
            _on_stdout(_err_msg)
        yield _STRUCTURED_OUTPUT_MARKER
        yield (_err_msg, "DEEPSEEK_API_KEY not configured")
        return

    _error = None

    # Phase 1: natural language reasoning (no format)
    if output_format is not None:
        _phase1_buffer = [""]
        yield from _stream_deepseek(messages, model, None, _phase1_buffer, _on_stdout)
        _phase1_content = _phase1_buffer[0]
        # Yield a sentinel BEFORE phase 2 tokens so TTS handler stops
        yield _STRUCTURED_OUTPUT_MARKER
        
        # Phase 2: structured JSON (with format)
        _phase2_buffer = [""]
        _schema_str = _json.dumps(output_format, indent=2) if isinstance(output_format, dict) else str(output_format)
        messages.append({"role": "assistant", "content": _phase1_content})
        
        messages.append({
            "role": "system",
            "content": f"Based on your reasoning above, provide the structured output as requested. The response must be a JSON object matching this schema:\n{_schema_str}",
        })
        
        # Now stream phase 2 with format
        yield from _stream_deepseek(messages, model, output_format, _phase2_buffer, _on_stdout)
        # Extract only the JSON portion for the output handle
        content_buffer[0] = _extract_json(_phase2_buffer[0])
    else:
        # No output format: single phase
        yield from _stream_deepseek(messages, model, None, content_buffer, _on_stdout)

    yield (content_buffer[0], _error)


def _extract_json(text):
    """
    Extract a JSON object from text that may contain extra content.
    
    Looks for the first '{' and last '}' to extract the JSON portion.
    Falls back to returning the full text if no JSON found.
    """
    _start = text.find("{")
    _end = text.rfind("}")
    if _start != -1 and _end != -1 and _end > _start:
        _json_str = text[_start:_end + 1]
        try:
            _json.loads(_json_str)
            return _json_str
        except _json.JSONDecodeError:
            pass
    return text


def _consume_stream(_gen):
    """
    Consume a generator that yields tokens (strings) and ends with a (output, error) tuple.
    Tokens are dispatched via the _on_stdout callback embedded in the generator side-effect.
    Returns the final (output, error) tuple.
    
    Filters out _STRUCTURED_OUTPUT_MARKER sentinel tuples. Only the final
    (output, error) tuple is returned.
    """
    _final = ("", None)
    for _item in _gen:
        if isinstance(_item, tuple) and _item is not _STRUCTURED_OUTPUT_MARKER:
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
    output_format=None,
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
            output_format,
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
    output_format=None,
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
        output_format,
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
    Consume an iterable/iterator of tokens, calling TTS for each complete sentence.
    
    Processes tokens into sentences in REAL-TIME using stream2sentence,
    so TTS audio begins playing as soon as a complete sentence is formed,
    without waiting for the entire LLM response to finish.
    
    Detects the _STRUCTURED_OUTPUT_MARKER sentinel tuple. Before the sentinel,
    sentences are sent to TTS as normal. After the sentinel, tokens are collected
    but NOT sent to TTS (they are structured JSON, not speech).
    
    Uses the `stream2sentence` library to reliably batch streaming tokens into
    sentence-level chunks. Each complete sentence is sent to TTS via either:
      1. The _on_tts callback (preferred) — delegates TTS to frontend/separate thread
      2. Direct HTTP POST to the TTS endpoint (fallback when no callback available)
    
    Args:
        tokens_iterable: An iterable that yields token strings or sentinel tuples
        voice_config: TTS config dict (or None/empty to skip TTS entirely)
        _on_tts: Optional callback function (node_id, token) for frontend-side TTS
    
    Returns:
        tuple of (collected_tokens: list, final_output: str, final_error: str or None)
    """
    from stream2sentence import generate_sentences as _generate_sentences

    _collected = []
    _final_output = ""
    _final_error = None
    _seen_sentinel = False

    if not voice_config or not voice_config.get("ttsUrl", "").strip():
        # No TTS configured — just consume tokens, filter out sentinels
        for _item in tokens_iterable:
            if isinstance(_item, str):
                _collected.append(_item)
            elif _item is _STRUCTURED_OUTPUT_MARKER:
                _seen_sentinel = True
            elif isinstance(_item, tuple) and _item is not _STRUCTURED_OUTPUT_MARKER:
                _final_output, _final_error = _item
        return (_collected, _final_output, _final_error)

    # TTS is configured — process tokens into sentences in real-time.
    _final = [None, None]  # [output, error] captured from final tuple

    def _sentence_batcher():
        """Yield tokens one at a time, stopping at sentinel."""
        nonlocal _seen_sentinel
        for _item in tokens_iterable:
            if isinstance(_item, str):
                yield _item
                _collected.append(_item)
            elif _item is _STRUCTURED_OUTPUT_MARKER:
                _seen_sentinel = True
                return  # stop feeding tokens to TTS after sentinel
            elif isinstance(_item, tuple) and _item is not _STRUCTURED_OUTPUT_MARKER:
                _final[0], _final[1] = _item
                return  # final (output, error) tuple — stop

    # Feed tokens through stream2sentence in real-time.
    for _sentence in _generate_sentences(
        _sentence_batcher(),
        minimum_sentence_length=5,
    ):
        _clean = _sentence.strip()
        if _clean:
            if _on_tts:
                _on_tts(_clean)
            else:
                _call_tts(_clean, voice_config)

    # If we saw the sentinel, consume remaining tokens (phase 2)
    # and look for the final (output, error) tuple.
    if _seen_sentinel and _final[0] is None:
        for _item in tokens_iterable:
            if isinstance(_item, str):
                _collected.append(_item)
            elif isinstance(_item, tuple) and _item is not _STRUCTURED_OUTPUT_MARKER:
                _final[0], _final[1] = _item

    return (_collected, _final[0] or "", _final[1])
