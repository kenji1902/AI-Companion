/**
 * Output node executor.
 * Passes through the first input value.
 */
const OutputNodeExecutor = {
  execute(inputs, config) {
    const inputValues = Object.values(inputs);
    const value = inputValues[0] || null;
    return {
      outputs: { output: value },
      log: { value },
      error: null,
    };
  },
};

module.exports = OutputNodeExecutor;
