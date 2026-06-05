/**
 * Join node executor.
 * Receives outputs from all parallel branches and runs user code to merge them.
 * Branch outputs are available as input variables.
 */
const { runPython } = require("../pythonRunner");

const DEFAULT_JOIN_CODE = `# Merge results from all parallel branches.
# Each branch's output is available as a variable.
# Example: combine into a single dict
result = {
    "branch_1": branch_output_1,
    "branch_2": branch_output_2,
}
`;

const JoinNodeExecutor = {
  execute(inputs, config) {
    return new Promise((resolve, reject) => {
      const code = config.code || DEFAULT_JOIN_CODE;
      const varDefs = config.inputs || {};
      const outputDefs = config.outputs || {};

      const payload = {
        code,
        inputs,
        var_defs: varDefs,
        output_defs: outputDefs,
      };

      runPython("run_code.py", payload, {
        onStdout: () => {},
        onResult(data) {
          resolve({
            outputs: data.outputs || {},
            log: { code, stdout: "", result: data.outputs },
            error: data.error || null,
          });
        },
        onError(err) {
          reject(err);
        },
      });
    });
  },
};

module.exports = JoinNodeExecutor;
