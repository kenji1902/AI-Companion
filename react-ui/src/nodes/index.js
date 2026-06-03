import InputNode, { executor as inputExecutor } from "./InputNode";
import LlmNode, { executor as llmExecutor } from "./LlmNode";
import OutputNode, { executor as outputExecutor } from "./OutputNode";
import TransformNode, { executor as transformExecutor } from "./TransformNode";

export const nodeTypes = {
  inputNode: InputNode,
  llmNode: LlmNode,
  outputNode: OutputNode,
  transformNode: TransformNode,
};

/**
 * Executor plugins for each node type.
 * Each executor has:
 *   - buildConfig(node) — builds the config object for the backend
 *   - execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) — runs the node
 *
 * Replace the type-checking switch in graphResolver.js.
 */
export const executors = {
  inputNode: inputExecutor,
  llmNode: llmExecutor,
  outputNode: outputExecutor,
  transformNode: transformExecutor,
};
