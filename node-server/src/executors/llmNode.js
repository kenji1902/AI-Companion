/**
 * LLM node executor.
 * Sends prompt to an LLM (placeholder for now).
 */
const LlmNodeExecutor = {
  execute(inputs, config) {
    const inputValues = Object.values(inputs);
    const prompt = inputValues[0] || "";
    const outputText = `[LLM echo: ${prompt.slice(0, 200)}]`;
    return {
      outputs: { output: outputText },
      log: { prompt, response: outputText },
      error: null,
    };
  },
};

module.exports = LlmNodeExecutor;
