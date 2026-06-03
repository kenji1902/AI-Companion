/**
 * Walk the flow graph upstream from a starting node,
 * resolve all inputs by traversing edges backward,
 * then execute each node on the backend.
 *
 * Flow:
 *   1. Start from the "play" node
 *   2. Walk backward through edges to resolve each input
 *   3. Execute each node (starting from the farthest upstream)
 *   4. Use resolved outputs as inputs for downstream nodes
 *   5. Return all results
 *
 * Execution is delegated to each node's executor plugin,
 * eliminating type-checking switches. See src/nodes/index.js executors.
 *
 * Caching: If a node is skipped (via skipMap), its cached result from the
 * previous run is used instead of executing it on the backend.
 */

import { executors } from "../nodes";

const VAR_PREFIX = "var-";
/**
 * Run the pipeline starting from `startNodeId`.
 * Calls callbacks as execution progresses so the UI can show results live.
 *
 * @param {string} startNodeId
 * @param {object[]} nodes - ReactFlow nodes
 * @param {object[]} edges - ReactFlow edges
 * @param {object} [options] - { cache, skipMap }
 * @param {object} [callbacks]
 * @returns {Promise<string[]>} executionOrder
 */
export async function runFromNode(startNodeId, nodes, edges, options = {}, callbacks = {}) {
  const { cache = {}, skipMap = {} } = options;
  const { onNodeStart, onNodeResult, onNodeStdout } = callbacks;
  const graph = buildGraph(nodes, edges);
  const executionOrder = topologicalSort(startNodeId, graph);
  const results = {};
  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node) continue;

    const nodeType = node.type;
    const nodeLabel = node.data?.label || nodeType;
    const executor = executors[nodeType];

    // Notify that this node is starting
    onNodeStart?.(nodeId);

    // Resolve inputs from upstream results (or cache for skipped upstream nodes)
    const resolvedInputs = resolveInputs(nodeId, graph, results);

    // Check if this node should be skipped (use cached result)
    if (skipMap[nodeId] && cache[nodeId]) {
      const cachedResult = cache[nodeId];
      const skipResult = { ...cachedResult, _skipped: true };
      results[nodeId] = skipResult;
      onNodeResult?.(skipResult);
      continue;
    }

    // Build config using the node's executor plugin
    const config = executor?.buildConfig?.(node) || {};

    // Execute using the node's executor plugin
    try {
      const backendResult = await executor?.execute?.(
        nodeId,
        nodeType,
        nodeLabel,
        resolvedInputs,
        config,
        onNodeStdout ? (line) => onNodeStdout(nodeId, line) : null,
      );
      results[nodeId] = backendResult;
      onNodeResult?.(backendResult);
    } catch (err) {
      const errorResult = {
        node_id: nodeId,
        node_type: nodeType,
        outputs: {},
        execution_log: {},
        error: err.message,
      };
      results[nodeId] = errorResult;
      onNodeResult?.(errorResult);
    }
  }

  // Clear running state at the end
  onNodeStart?.(null);

  return executionOrder;
}
/**
 * Build a graph adjacency from nodes and edges.
 */
function buildGraph(nodes, edges) {
  const graph = {};
  for (const node of nodes) {
    graph[node.id] = {
      node,
      upstream: [],   // edges where this node is the target
      downstream: [], // edges where this node is the source
    };
  }
  for (const edge of edges) {
    if (graph[edge.source]) {
      graph[edge.source].downstream.push(edge);
    }
    if (graph[edge.target]) {
      graph[edge.target].upstream.push(edge);
    }
  }
  return graph;
}

/**
 * Topological sort — returns node IDs in execution order (upstream first).
 * Only walks UPSTREAM from startNodeId, never downstream.
 * This means clicking play on a node only executes that node and its dependencies,
 * not nodes further down the pipeline.
 */
function topologicalSort(startNodeId, graph) {
  const visited = new Set();
  const order = [];

  function collectUpstream(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);
  const entry = graph[nodeId];
    if (!entry) return;

    // First visit all upstream nodes (dependencies)
  for (const edge of entry.upstream) {
      collectUpstream(edge.source);
    }

    order.push(nodeId);
  }

  // Collect all upstream dependencies, including the start node itself
  collectUpstream(startNodeId);

  return order;
}
/**
 * Resolve input values for a node from upstream execution results.
 */
function resolveInputs(nodeId, graph, results) {
  const entry = graph[nodeId];
  if (!entry) return {};
  const inputs = {};

  for (const edge of entry.upstream) {
    const sourceResult = results[edge.source];
    if (!sourceResult) continue;

    // Get the output value from the source node
    const sourceOutputs = sourceResult.outputs || {};
    const sourceValue = sourceOutputs[edge.sourceHandle] || sourceOutputs["output"] || sourceOutputs["result"];

    // Map to this node's target handle
    const targetHandle = edge.targetHandle;
    const inputName = targetHandle.startsWith(VAR_PREFIX)
      ? targetHandle.slice(VAR_PREFIX.length)
      : targetHandle;

    inputs[inputName] = sourceValue;
  }

  return inputs;
}

