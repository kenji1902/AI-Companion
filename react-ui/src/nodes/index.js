import InputNode, { executor as inputExecutor } from "./InputNode";
import LlmNode, { executor as llmExecutor } from "./LlmNode";
import OutputNode, { executor as outputExecutor } from "./OutputNode";
import TransformNode, { executor as transformExecutor } from "./TransformNode";
import SplitterNode, { executor as splitterExecutor } from "./SplitterNode";
import JoinNode, { executor as joinExecutor } from "./JoinNode";
import VoiceNode, { executor as voiceExecutor } from "./VoiceNode";
import ScopeNode, { executor as scopeExecutor } from "./ScopeNode";
import CollectorNode, { executor as collectorExecutor } from "./CollectorNode";

export const nodeTypes = {
  inputNode: InputNode,
  llmNode: LlmNode,
  outputNode: OutputNode,
  transformNode: TransformNode,
  splitterNode: SplitterNode,
  joinNode: JoinNode,
  voiceNode: VoiceNode,
  scopeNode: ScopeNode,
  collectorNode: CollectorNode,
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
  splitterNode: splitterExecutor,
  joinNode: joinExecutor,
  voiceNode: voiceExecutor,
  scopeNode: scopeExecutor,
  collectorNode: collectorExecutor,
};
