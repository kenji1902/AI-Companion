/**
 * Node executor registry.
 * Each node type registers its executor here.
 */
const InputNodeExecutor = require("./inputNode");
const LlmNodeExecutor = require("./llmNode");
const OutputNodeExecutor = require("./outputNode");
const TransformNodeExecutor = require("./transformNode");

const _executors = {};

function register(nodeType, executor) {
  _executors[nodeType] = executor;
}

function getExecutor(nodeType) {
  return _executors[nodeType] || null;
}

// Register all node types
register("inputNode", InputNodeExecutor);
register("llmNode", LlmNodeExecutor);
register("outputNode", OutputNodeExecutor);
register("transformNode", TransformNodeExecutor);

module.exports = { getExecutor, register };
