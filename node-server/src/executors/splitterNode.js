/**
 * Splitter node executor.
 * Each output passes through the value of its corresponding input on the same row.
 *
 * Example:
 *   variables = [{ name: "text" }, { name: "flag" }]
 *   outputs = [{ name: "branch1" }, { name: "branch2" }]
 *   inputs = { text: "hello", flag: true }
 *   Result: out-branch1 = "hello"      (value of input "text")
 *           out-branch2 = true         (value of input "flag")
 *
 * Variables and outputs are positionally matched:
 *   output[i] passes through variable[i]'s value.
 */
const SplitterNodeExecutor = {
  execute(inputs, config) {
    const varDefs = config.inputs || {};
    const outputDefs = config.outputs || {};
    const varNames = Object.keys(varDefs);

    const outputs = {};
    let i = 0;
    for (const outName of Object.keys(outputDefs)) {
      const varName = varNames[i] || "default-input";
      outputs[`out-${outName}`] = inputs[varName] !== undefined ? inputs[varName] : inputs;
      i++;
    }

    if (Object.keys(outputDefs).length === 0) {
      outputs["result"] = inputs;
    }

    return {
      outputs,
      log: { stdout: "", result: outputs },
      error: null,
    };
  },
};

module.exports = SplitterNodeExecutor;
