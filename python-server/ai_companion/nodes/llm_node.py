"""
LLM node executor.
Supports Ollama (local) and DeepSeek (API).
Combines system prompt + tool prompts, sends to selected model,
parses tool calls from response, executes tools, and returns final answer.
Supports variable interpolation in system prompt via {varname} syntax.
Also supports streaming output via execute_stream() for real-time token output.
"""

import os
import re
import json
import httpx
import string

from .base import BaseNodeExecutor

# Ollama
OLLAMA_BASE = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# DeepSeek
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE = "https://api.deepseek.com"


class LlmNodeExecutor(BaseNodeExecutor):
    node_type = "llmNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        return self._execute(inputs, config)

    def execute_stream(self, inputs: dict, config: dict):
        """
        Execute the LLM node with streaming token output.
        Yields SSE-compatible dicts:
            {"type": "stdout", "line": str}  -- for each token/chunk
            {"type": "result", "data": {...}} -- final result
        """
        model = config.get("model", "ollama")
        ollama_model = config.get("ollamaModel", "mistral")
        deepseek_model = config.get("deepseekModel", "deepseek-chat")
        tool_configs = config.get("tools", {})
        static_system_prompt = config.get("systemPrompt", "")
        static_user_message = config.get("userMessage", "")

        # Build messages (same as _execute)
        system_parts = []
        if static_system_prompt:
            filled_prompt = _interpolate(static_system_prompt, inputs)
            system_parts.append(filled_prompt)
        wired_system_prompt = inputs.get("system_prompt")
        if wired_system_prompt:
            system_parts.append(str(wired_system_prompt))
        if isinstance(tool_configs, dict):
            for tool_name, tool_cfg in tool_configs.items():
                if tool_cfg.get("enabled", True) and tool_cfg.get("prompt"):
                    system_parts.append(f"\n### Tool: {tool_name}\n{tool_cfg['prompt']}")

        messages = []
        if system_parts:
            messages.append({"role": "system", "content": "\n".join(system_parts)})
        user_content = static_user_message or inputs.get("user_message")
        if user_content:
            messages.append({"role": "user", "content": user_content})
        if not messages:
            messages.append({"role": "user", "content": "Continue"})

        try:
            # Collect all tokens into a buffer for the final full response
            full_content_chunks = []

            if model == "deepseek":
                yield from self._call_deepseek_stream(messages, deepseek_model, tool_configs, full_content_chunks)
            else:
                yield from self._call_ollama_stream(messages, ollama_model, tool_configs, full_content_chunks)

            full_content = "".join(full_content_chunks)

            # Check for tool calls
            tool_results = self._execute_tool_calls(full_content, tool_configs)
            if tool_results:
                yield {"type": "stdout", "line": f"\n\n[Tool calls detected: {[t['name'] for t in tool_results]}]\n"}
                yield {"type": "stdout", "line": "Executing tools and generating final answer...\n\n"}
                messages.append({"role": "assistant", "content": full_content})
                messages.append({
                    "role": "system",
                    "content": f"Tool results:\n" + "\n".join(
                        f"{t['name']}: {t['result']}" for t in tool_results
                    ) + "\n\nBased on these results, provide your final answer.",
                })
                # Second call - also stream
                if model == "deepseek":
                    yield from self._call_deepseek_stream(messages, deepseek_model, tool_configs, full_content_chunks)
                else:
                    yield from self._call_ollama_stream(messages, ollama_model, tool_configs, full_content_chunks)
                full_content = "".join(full_content_chunks)

            yield {
                "type": "result",
                "data": {
                    "outputs": {"output": full_content},
                    "log": {"model": model, "prompt": messages, "response": full_content, "tool_calls": tool_results if tool_results else None},
                    "error": None,
                }
            }
        except Exception as e:
            yield {
                "type": "result",
                "data": {
                    "outputs": {"output": f"[Error: {e}]"},
                    "log": {"error": str(e)},
                    "error": str(e),
                }
            }

    def _call_ollama_stream(self, messages, model, tool_configs, chunk_buffer):
        """Stream from Ollama API, yielding tokens as stdout events."""
        url = f"{OLLAMA_BASE}/api/chat"
        try:
            with httpx.Client(timeout=120) as client:
                with client.stream(
                    "POST",
                    url,
                    json={"model": model, "messages": messages, "stream": True},
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if "message" in data and "content" in data["message"]:
                            token = data["message"]["content"]
                            chunk_buffer.append(token)
                            yield {"type": "stdout", "line": token}
                        if data.get("done", False):
                            break
        except Exception as e:
            yield {"type": "stdout", "line": f"\n[Ollama streaming error: {e}]\n"}
            raise

    def _call_deepseek_stream(self, messages, model, tool_configs, chunk_buffer):
        """Stream from DeepSeek API, yielding tokens as stdout events."""
        if not DEEPSEEK_API_KEY:
            yield {"type": "stdout", "line": "\n[Error: DEEPSEEK_API_KEY not configured]\n"}
            raise ValueError("DEEPSEEK_API_KEY not configured")

        url = f"{DEEPSEEK_BASE}/v1/chat/completions"
        try:
            with httpx.Client(timeout=120) as client:
                with client.stream(
                    "POST",
                    url,
                    json={"model": model, "messages": messages, "stream": True},
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    },
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str.strip() == "[DONE]":
                                break
                            try:
                                data = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            choice = data.get("choices", [{}])[0]
                            delta = choice.get("delta", {})
                            token = delta.get("content", "")
                            if token:
                                chunk_buffer.append(token)
                                yield {"type": "stdout", "line": token}
        except Exception as e:
            yield {"type": "stdout", "line": f"\n[DeepSeek streaming error: {e}]\n"}
            raise

    def _execute(self, inputs: dict, config: dict) -> dict:
        model = config.get("model", "ollama")
        ollama_model = config.get("ollamaModel", "mistral")
        deepseek_model = config.get("deepseekModel", "deepseek-chat")
        tool_configs = config.get("tools", {})
        static_system_prompt = config.get("systemPrompt", "")
        static_user_message = config.get("userMessage", "")

        # Build system message with variable interpolation
        system_parts = []

        if static_system_prompt:
            # Replace {varname} placeholders with wired input values
            filled_prompt = _interpolate(static_system_prompt, inputs)
            system_parts.append(filled_prompt)

        wired_system_prompt = inputs.get("system_prompt")
        if wired_system_prompt:
            system_parts.append(str(wired_system_prompt))

        # Inject tool prompts
        if isinstance(tool_configs, dict):
            for tool_name, tool_cfg in tool_configs.items():
                if tool_cfg.get("enabled", True) and tool_cfg.get("prompt"):
                    system_parts.append(f"\n### Tool: {tool_name}\n{tool_cfg['prompt']}")

        messages = []
        if system_parts:
            messages.append({"role": "system", "content": "\n".join(system_parts)})

        # User message — only add if provided
        user_content = static_user_message or inputs.get("user_message")
        if user_content:
            messages.append({"role": "user", "content": user_content})

        # Ensure at least one message exists (Ollama/OpenAI require it)
        if not messages:
            messages.append({"role": "user", "content": "Continue"})

        if model == "deepseek":
            return self._call_deepseek(messages, deepseek_model, tool_configs)

        return self._call_ollama(messages, ollama_model, tool_configs)

    def _call_ollama(self, messages: list, model: str, tool_configs: dict) -> dict:
        url = f"{OLLAMA_BASE}/api/chat"

        try:
            resp = httpx.post(
                url,
                json={"model": model, "messages": messages, "stream": False},
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data.get("message", {}).get("content", json.dumps(data))

            # Check for tool calls
            tool_results = self._execute_tool_calls(content, tool_configs)
            if tool_results:
                messages.append({"role": "assistant", "content": content})
                messages.append({
                    "role": "system",
                    "content": f"Tool results:\n" + "\n".join(
                        f"{t['name']}: {t['result']}" for t in tool_results
                    ) + "\n\nBased on these results, provide your final answer.",
                })
                resp2 = httpx.post(
                    url,
                    json={"model": model, "messages": messages, "stream": False},
                    timeout=120,
                )
                resp2.raise_for_status()
                data2 = resp2.json()
                content = data2.get("message", {}).get("content", json.dumps(data2))

            return {
                "outputs": {"output": content},
                "log": {"model": model, "prompt": messages, "response": content, "tool_calls": tool_results if tool_results else None},
                "error": None,
            }
        except Exception as e:
            return {
                "outputs": {"output": f"[Error: {e}]"},
                "log": {"error": str(e)},
                "error": str(e),
            }

    def _call_deepseek(self, messages: list, model: str, tool_configs: dict) -> dict:
        if not DEEPSEEK_API_KEY:
            return {
                "outputs": {"output": "[Error: DEEPSEEK_API_KEY not configured]"},
                "log": {"error": "No API key"},
                "error": "DEEPSEEK_API_KEY not set",
            }

        url = f"{DEEPSEEK_BASE}/v1/chat/completions"

        try:
            resp = httpx.post(
                url,
                json={"model": model, "messages": messages, "stream": False},
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                },
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", json.dumps(data))

            # Check for tool calls
            tool_results = self._execute_tool_calls(content, tool_configs)
            if tool_results:
                messages.append({"role": "assistant", "content": content})
                messages.append({
                    "role": "system",
                    "content": f"Tool results:\n" + "\n".join(
                        f"{t['name']}: {t['result']}" for t in tool_results
                    ) + "\n\nBased on these results, provide your final answer.",
                })
                resp2 = httpx.post(
                    url,
                    json={"model": model, "messages": messages, "stream": False},
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    },
                    timeout=120,
                )
                resp2.raise_for_status()
                data2 = resp2.json()
                content = data2.get("choices", [{}])[0].get("message", {}).get("content", json.dumps(data2))

            return {
                "outputs": {"output": content},
                "log": {"model": model, "prompt": messages, "response": content, "tool_calls": tool_results if tool_results else None},
                "error": None,
            }
        except Exception as e:
            return {
                "outputs": {"output": f"[Error: {e}]"},
                "log": {"error": str(e)},
                "error": str(e),
            }

    def _execute_tool_calls(self, content: str, tool_configs: dict) -> list:
        """Parse LLM response for tool call patterns and execute them."""
        results = []
        pattern = r'\[(\w+):\s*(.*?)\]'
        for match in re.finditer(pattern, content, re.IGNORECASE):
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
                    result = f"[Web search for '{args}' — requires search API key]"
                else:
                    result = f"Unknown tool: {tool_name}"
                results.append({"name": tool_name, "args": args, "result": result})

        return results


def _interpolate(template: str, variables: dict) -> str:
    """
    Replace {varname} placeholders in a string with values from the variables dict.
    Uses string.Template safe_substitute so unknown placeholders are left as-is.
    """
    if not variables:
        return template

    def replace_braces(match):
        return "${" + match.group(1) + "}"

    # Convert {varname} to ${varname} for string.Template syntax
    template_converted = re.sub(r'\{(\w+)\}', replace_braces, template)

    try:
        t = string.Template(template_converted)
        safe_vars = {k: str(v) for k, v in variables.items() if v is not None}
        return t.safe_substitute(safe_vars)
    except Exception:
        return template
