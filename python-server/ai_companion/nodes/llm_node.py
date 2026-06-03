"""
LLM node executor.
Sends prompt to an LLM (placeholder for now).
"""

from .base import BaseNodeExecutor


class LlmNodeExecutor(BaseNodeExecutor):
    node_type = "llmNode"

    def execute(self, inputs: dict, config: dict) -> dict:
        input_values = list(inputs.values())
        prompt = input_values[0] if input_values else ""
        output_text = self._run_llm(prompt)
        return {
            "outputs": {"output": output_text},
            "log": {"prompt": prompt, "response": output_text},
            "error": None,
        }

    def _run_llm(self, prompt: str) -> str:
        """Run an LLM call. Placeholder for future integration."""
        return f"[LLM echo: {prompt[:200]}]"
