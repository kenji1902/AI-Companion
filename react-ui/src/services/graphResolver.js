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
 */

import { executeNode, executeNodeStream } from "./api";

const VAR_PREFIX = "var-";

/**
 * Run the pipeline starting from `startNodeId`.
 * Calls callbacks as execution progresses so the UI can show results live.
 *
 * @param {string} startNodeId
 * @param {object[]} nodes - ReactFlow nodes
 * @param {object[]} edges - ReactFlow edges
 * @param {object} callbacks
 * @param {function} [callbacks.onNodeStart] - called with nodeId when a node starts
 * @param {function} [callbacks.onNodeResult] - called with result object after each node completes
 * @param {function} [callbacks.onNodeStdout] - called with (nodeId, line) for real-time stdout
 * @returns {Promise<string[]>} executionOrder — the order nodes were executed in
 */
export async function runFromNode(startNodeId, nodes, edges, callbacks = {}) {
  const { onNodeStart, onNodeResult, onNodeStdout } = callbacks;
  const graph = buildGraph(nodes, edges);
  const executionOrder = topologicalSort(startNodeId, graph);

  const results = {};

  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node) continue;

    // Notify that this node is starting
    onNodeStart?.(nodeId);

    // Resolve inputs from upstream results
    const resolvedInputs = resolveInputs(nodeId, graph, results);

    // Build config from the node's data (ReactFlow format)
    const config = buildConfig(node);

    // Execute on backend — use streaming for transform nodes
    try {
      if (node.type === "transformNode") {
        const backendResult = await executeNodeStreaming(
          nodeId,
          node.type,
          node.data?.label || node.type,
          resolvedInputs,
          config,
          onNodeStdout ? (line) => onNodeStdout(nodeId, line) : null,
        );
        results[nodeId] = backendResult;
        onNodeResult?.(backendResult);
      } else {
        const backendResult = await executeNode(
          nodeId,
          node.type,
          node.data?.label || node.type,
          resolvedInputs,
          config,
        );
        results[nodeId] = backendResult;
        onNodeResult?.(backendResult);
      }
    } catch (err) {
      const errorResult = {
        node_id: nodeId,
        node_type: node.type,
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
 * Execute a node using the streaming SSE endpoint for real-time stdout.
 * Returns a promise that resolves with the final result.
 */
function executeNodeStreaming(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
  return new Promise((resolve, reject) => {
    const stream = executeNodeStream(nodeId, nodeType, nodeLabel, inputs, config);

    stream.onStdout((line) => {
      // Send just the raw line (no accumulation) — frontend appends
      onStdout?.(line);
    });

    stream.onResult((result) => {
      resolve(result);
    });

    stream.onError((err) => {
      reject(err);
    });
  });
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

/**
 * Build config object from a ReactFlow node's data for the backend.
 */
function buildConfig(node) {
  const data = node.data || {};
  const config = {};

  if (node.type === "transformNode") {
    // Convert variables array to inputs object
    const variables = data.variables || [];
    const inputs = {};
    for (const v of variables) {
      inputs[v.name] = { type: "any", default: v.value || "" };
    }
    config.inputs = inputs;

    // Convert outputs array
    const outputs = data.outputs || [];
    const outputMap = {};
    for (const o of outputs) {
      outputMap[o.name] = { type: "any" };
    }
    config.outputs = outputMap;

    config.code = data.code || "";
  }

  if (node.type === "inputNode") {
    config.description = data.description || "";
  }

  return config;
}
