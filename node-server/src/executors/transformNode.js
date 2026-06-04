/**
 * Transform node executor.
 * Executes user-provided Python code by spawning a Python subprocess.
 * Streams stdout lines in real-time via callback.
 */
const { runPython } = require("../pythonRunner");
const TransformNodeExecutor = {
  /**
   * Execute transform code (batched — waits for completion).
   */
  execute(inputs, config) {
    return new Promise((resolve, reject) => {
      this._executeStream(inputs, config, {
        onResult(result) { resolve(result); },
        onError(err) { reject(err); },
      });
    });
  },

  /**
   * Execute transform code with real-time streaming.
   */
  _executeStream(inputs, config, callbacks) {
    const { onStdout, onOutput, onResult, onError } = callbacks;
    const code = config.code || "";
    const varDefs = config.inputs || {};
    const outputDefs = config.outputs || {};

    const payload = { code, inputs, var_defs: varDefs, output_defs: outputDefs };

    runPython("run_code.py", payload, {
      onStdout,
      onOutput,
      onResult(data) {
          onResult?.({
          outputs: data.outputs || {},
          log: { code, stdout: "", result: data.outputs },
          error: data.error || null,
          });
      },
      onError,
    });
  },
};

module.exports = TransformNodeExecutor;

