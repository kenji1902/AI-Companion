/**
 * Input node executor.
 * Returns its description/prompt as output.
 */
const InputNodeExecutor = {
  execute(inputs, config) {
    const value = config.description || "[inputNode]";
    return {
      outputs: { output: value },
      log: { value },
      error: null,
    };
  },
};

module.exports = InputNodeExecutor;
