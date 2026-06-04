/**
 * Reactive engine — watches node outputs for changes and determines
 * which downstream nodes need re-execution.
 *
 * When a node's output marked with `reactive: true` (the λ button)
 * changes value, all nodes that depend on it are identified for
 * automatic re-execution.
 *
 * This runs on the backend so the behavior is preserved even without
 * the React UI (production mode).
 */
const { loadFlow, saveFlow } = require("./flowStore");

/**
 * Deep compare — uses JSON.stringify for primitive/plain-object equality.
 */
function hasChanged(a, b) {
  if (a === b) return false;
  try {
    return JSON.stringify(a) !== JSON.stringify(b);
  } catch {
    return true;
  }
}

/**
 * Build downstream adjacency from a list of edges.
 * Returns: { [sourceNodeId]: [targetNodeId, ...] }
 */
function buildDownstreamMap(edges) {
  const map = {};
  for (const edge of edges) {
    if (!map[edge.source]) map[edge.source] = [];
    if (!map[edge.target]) map[edge.target] = [];
    map[edge.source].push(edge.target);
  }
  return map;
}

/**
 * Find which reactive outputs changed and which downstream nodes are affected.
 *
 * @param {object} prevOutputs - { [nodeId]: { [outName]: value } }
 * @param {object} newOutputs  - { [nodeId]: { [outName]: value } }
 * @param {string} nodeId      - The node that just executed
 * @param {object[]} nodes     - Full node list (from flow)
 * @param {object[]} edges     - Full edge list (from flow)
 * @returns {string[]}         - Array of downstream node IDs to re-execute
 */
function findAffectedDownstream(prevOutputs, newOutputs, nodeId, nodes, edges) {
  const node = nodes.find((n) => n.id === nodeId);
  if (!node) return [];

  // Get the output definitions — the backend store stores them in
  // node.config.outputs as an object: { out1: { type: "any", reactive: true } }
  // The frontend ReactFlow format stores them in node.data.outputs as an array.
  const localConfig = node.data?.config || node.config || {};
  const configOutputDefs = localConfig.outputs || {};

  // Convert object format to array format
  const allOutputDefs = Object.entries(configOutputDefs).map(([name, def]) => ({
    name,
    reactive: typeof def === 'object' ? !!def.reactive : false,
  }));

  // Check each output def to see if it's reactive AND changed
  const prev = prevOutputs[nodeId] || {};
  const curr = newOutputs[nodeId] || {};
  let anyReactiveChanged = false;

  for (const outDef of allOutputDefs) {
    if (!outDef.reactive) continue;
    const outName = outDef.name;

    // Outputs may be stored with "out-" prefix handle name
    // Check both the bare name and the handle-prefixed version
    const handleName = `out-${outName}`;
    const prevVal = prev[handleName] !== undefined ? prev[handleName] : prev[outName];
    const currVal = curr[handleName] !== undefined ? curr[handleName] : curr[outName];

    if (hasChanged(prevVal, currVal)) {
      anyReactiveChanged = true;
      break;
    }
  }

  if (!anyReactiveChanged) return [];

  // Find all direct downstream nodes
  const downstreamMap = buildDownstreamMap(edges);
  return downstreamMap[nodeId] || [];
}

/**
 * Store previous outputs for a node (persisted in memory and SQLite).
 */
class ReactiveEngine {
  constructor() {
    // In-memory store of last known outputs
    // { [nodeId]: { [outName]: value } }
    this.prevOutputs = {};
  }

  /**
   * Initialize from a saved flow's last outputs.
   */
  initFromFlow(flowId = "flow-main") {
    try {
      const flow = loadFlow(flowId);
      if (flow && flow._lastOutputs) {
        this.prevOutputs = flow._lastOutputs;
      }
    } catch {
      this.prevOutputs = {};
    }
  }

  /**
   * Persist current prevOutputs to the flow store.
   */
  persist(flowId = "flow-main") {
    try {
      const flow = loadFlow(flowId);
      if (flow) {
        flow._lastOutputs = this.prevOutputs;
        saveFlow(flow);
      }
    } catch {
      // Silently fail — persistence is best-effort
    }
  }

  /**
   * Call this when a node finishes executing.
   * Returns the list of downstream node IDs that should be re-executed
   * due to reactive output changes.
   *
   * @param {string} nodeId
   * @param {object} outputs - { outName: value, ... }
   * @param {object[]} nodes - Full node list
   * @param {object[]} edges - Full edge list
   * @returns {string[]} downstreamNodeIds
   */
  onNodeExecuted(nodeId, outputs, nodes, edges) {
    // Store new outputs
    const newOutputs = { ...(this.prevOutputs[nodeId] || {}), ...outputs };
    const prevOutputsSnapshot = { ...this.prevOutputs };
    this.prevOutputs[nodeId] = newOutputs;

    // Find affected downstream nodes
    const affected = findAffectedDownstream(
      prevOutputsSnapshot,
      this.prevOutputs,
      nodeId,
      nodes,
      edges
    );

    // Auto-persist after each execution
    this.persist();

    return affected;
  }

  /**
   * Get last known outputs for a node.
   */
  getLastOutputs(nodeId) {
    return this.prevOutputs[nodeId] || {};
  }

  /**
   * Reset all stored outputs.
   */
  reset() {
    this.prevOutputs = {};
    this.persist();
  }
}

// Singleton
const reactiveEngine = new ReactiveEngine();

module.exports = { reactiveEngine, findAffectedDownstream, buildDownstreamMap };

