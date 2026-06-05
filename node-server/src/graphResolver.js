/**
 * Backend graph resolver.
 * Handles flow orchestration: topological sort, parallel branch execution (Splitter),
 * and branch merging (Join). Results are streamed via SSE callbacks.
 *
 * This mirrors the logic from the frontend's graphResolver.js
 * but runs server-side so the backend can execute flows independently.
 */

const { getExecutor } = require("./executors");

const VAR_PREFIX = "var-";

/**
 * Build a graph adjacency from nodes and edges.
 */
function buildGraph(nodes, edges) {
  const graph = {};
  for (const node of nodes) {
    graph[node.id] = {
      node,
      upstream: [],
      downstream: [],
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
 */
function topologicalSort(startNodeId, graph) {
  const visited = new Set();
  const order = [];

  function collectUpstream(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);
    const entry = graph[nodeId];
    if (!entry) return;

    for (const edge of entry.upstream) {
      collectUpstream(edge.source);
    }

    order.push(nodeId);
  }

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

    const sourceOutputs = sourceResult.outputs || {};
    const sourceValue = sourceOutputs[edge.sourceHandle] || sourceOutputs["output"] || sourceOutputs["result"];

    const targetHandle = edge.targetHandle;
    const inputName = targetHandle && targetHandle.startsWith(VAR_PREFIX)
      ? targetHandle.slice(VAR_PREFIX.length)
      : targetHandle || "default-input";

    inputs[inputName] = sourceValue;
  }

  return inputs;
}

/**
 * Resolve ALL input values for a join node from upstream results.
 */
function resolveAllInputs(nodeId, graph, results) {
  const entry = graph[nodeId];
  if (!entry) return {};
  const inputs = {};

  const upstreamEdges = entry.upstream;
  if (upstreamEdges.length === 0) return {};

  for (const edge of upstreamEdges) {
    const sourceResult = results[edge.source];
    if (!sourceResult) return {};

    const sourceOutputs = sourceResult.outputs || {};
    const sourceValue = sourceOutputs[edge.sourceHandle] || sourceOutputs["output"] || sourceOutputs["result"] || sourceOutputs;

    const targetHandle = edge.targetHandle;
    const inputName = targetHandle && targetHandle.startsWith(VAR_PREFIX)
      ? targetHandle.slice(VAR_PREFIX.length)
      : targetHandle || `branch_${edge.source}`;

    inputs[inputName] = sourceValue;
  }

  return inputs;
}

/**
 * Check if a node is part of a parallel branch (downstream of a splitter).
 */
function isPartOfBranch(nodeId, graph) {
  const entry = graph[nodeId];
  if (!entry) return false;

  const visited = new Set();
  function walkUpstream(id) {
    if (visited.has(id)) return false;
    visited.add(id);

    const e = graph[id];
    if (!e) return false;

    for (const edge of e.upstream) {
      const srcNode = graph[edge.source];
      if (!srcNode) continue;
      const srcType = srcNode.node?.type;
      if (srcType === "splitterNode") return true;
      if (srcType === "joinNode") return false;
      if (walkUpstream(edge.source)) return true;
    }
    return false;
  }

  return walkUpstream(nodeId);
}

/**
 * Execute a single node and return the result.
 * Calls onNodeResult(result) if provided so callers can stream results live.
 */
async function executeNode(nodeId, node, inputs, graph, results, options, callbacks = {}) {
  const { cache = {}, skipMap = {} } = options;
  const { onNodeResult, onNodeStdout } = callbacks;
  const nodeType = node.type;
  const nodeLabel = node.data?.label || nodeType;
  const executor = getExecutor(nodeType);

  if (!executor) {
    const errorResult = { node_id: nodeId, node_type: nodeType, outputs: {}, execution_log: {}, error: `Unknown executor for type: ${nodeType}` };
    results[nodeId] = errorResult;
    onNodeResult?.(errorResult);
    return errorResult;
  }

  console.log(`[graphResolver] Executing node ${node.type} (${nodeId}) with inputs:`, JSON.stringify(inputs));

  // Check skip map
  if (skipMap[nodeId] && cache[nodeId]) {
    const cachedResult = { ...cache[nodeId], _skipped: true };
    results[nodeId] = cachedResult;
    onNodeResult?.(cachedResult);
    console.log(`[graphResolver] Skipped node ${nodeId} (cached)`);
    return cachedResult;
  }

  const config = node.config || {};

  try {
    // Use streaming if available
    if (typeof executor._executeStream === "function" && onNodeStdout) {
      console.log(`[graphResolver] Streaming node ${nodeId}`);
      return await executeNodeStreaming(nodeId, node, inputs, config, executor, results, callbacks);
    }

    // Batch execution fallback
    console.log(`[graphResolver] Batch executing node ${nodeId}`);
    const backendResult = await executor.execute(inputs, config);
    const result = {
      node_id: nodeId,
      node_type: nodeType,
      node_label: nodeLabel,
      outputs: backendResult.outputs || {},
      execution_log: backendResult.log || {},
      error: backendResult.error || null,
    };
    results[nodeId] = result;
    onNodeResult?.(result);
    return result;
  } catch (err) {
    const errorResult = { node_id: nodeId, node_type: nodeType, outputs: {}, execution_log: {}, error: err.message };
    results[nodeId] = errorResult;
    onNodeResult?.(errorResult);
    return errorResult;
  }
}

/**
 * Execute a node with streaming support (transform node).
 */
function executeNodeStreaming(nodeId, node, inputs, config, executor, results, callbacks) {
  const { onNodeResult, onNodeStdout } = callbacks;

  return new Promise((resolve, reject) => {
    executor._executeStream(inputs, config, {
      onStdout(line) {
        onNodeStdout?.(nodeId, line);
      },
      onResult(backendResult) {
        const result = {
          node_id: nodeId,
          node_type: node.type,
          node_label: node.data?.label || node.type,
          outputs: backendResult.outputs || {},
          execution_log: backendResult.log || {},
          error: backendResult.error || null,
        };
        results[nodeId] = result;
        onNodeResult?.(result);
        resolve(result);
      },
      onError(err) {
        const errorResult = { node_id: nodeId, node_type: node.type, outputs: {}, execution_log: {}, error: err.message };
        results[nodeId] = errorResult;
        onNodeResult?.(errorResult);
        reject(err);
      },
    });
  });
}

/**
 * Execute all downstream branches from a splitter node in parallel.
 */
async function executeParallelBranches(splitterNodeId, graph, nodes, results, options, callbacks) {
  const splitterEntry = graph[splitterNodeId];
  if (!splitterEntry) return;

  const branchesByHandle = {};
  for (const edge of splitterEntry.downstream) {
    const handle = edge.sourceHandle || "default";
    if (!branchesByHandle[handle]) branchesByHandle[handle] = [];
    branchesByHandle[handle].push(edge);
  }

  console.log(`[graphResolver] Splitter ${splitterNodeId} has ${Object.keys(branchesByHandle).length} branches`);

  const branchPromises = Object.values(branchesByHandle).map((edges) => {
    console.log(`[graphResolver] Starting branch from ${splitterNodeId} -> ${edges.map(e => `${e.sourceHandle} -> ${e.target}`).join(', ')}`);
    return executeBranchPath(edges, graph, nodes, results, options, callbacks);
  });

  await Promise.all(branchPromises);
  console.log(`[graphResolver] All branches from splitter ${splitterNodeId} completed`);
}

/**
 * Walk a single branch downstream and execute all nodes in sequence.
 */
async function executeBranchPath(startEdges, graph, nodes, results, options, callbacks) {
  const visited = new Set();

  async function walkAndExecute(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);

    const node = nodes.find((n) => n.id === nodeId);
    if (!node) return;

    const nodeType = node.type;
    if (nodeType === "joinNode" || nodeType === "splitterNode") return;

    const inputs = resolveInputs(nodeId, graph, results);
    await executeNode(nodeId, node, inputs, graph, results, options, callbacks);

    const entry = graph[nodeId];
    if (entry) {
      for (const edge of entry.downstream) {
        await walkAndExecute(edge.target);
      }
    }
  }

  for (const edge of startEdges) {
    await walkAndExecute(edge.target);
  }
}

/**
 * Run the flow starting from `startNodeId`.
 * Calls onNodeStart/onNodeResult/onNodeStdout as execution progresses.
 *
 * @param {string} startNodeId
 * @param {object[]} nodes - Serialized flow nodes (with .config)
 * @param {object[]} edges - Flow edges
 * @param {object} options - { cache, skipMap }
 * @param {object} callbacks - { onNodeStart, onNodeResult, onNodeStdout }
 * @returns {Promise<object>} results map
 */
async function runFlow(startNodeId, nodes, edges, options = {}, callbacks = {}) {
  const { onNodeStart, onNodeResult, onNodeStdout } = callbacks;
  const graph = buildGraph(nodes, edges);
  const executionOrder = topologicalSort(startNodeId, graph);
  const results = {};

  // First pass: execute non-join nodes
  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node) continue;

    const nodeType = node.type;
    if (nodeType === "joinNode") continue;
    if (isPartOfBranch(nodeId, graph)) {
      console.log(`[graphResolver] Skipping branch node ${nodeId} in main loop`);
      continue;
    }

    onNodeStart?.(nodeId);
    const inputs = resolveInputs(nodeId, graph, results);
    await executeNode(nodeId, node, inputs, graph, results, options, { onNodeResult, onNodeStdout });

    if (nodeType === "splitterNode") {
      await executeParallelBranches(nodeId, graph, nodes, results, options, { onNodeResult, onNodeStdout });
    }
  }

  // Second pass: execute join nodes
  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node || node.type !== "joinNode") continue;

    onNodeStart?.(nodeId);
    const inputs = resolveAllInputs(nodeId, graph, results);
    await executeNode(nodeId, node, inputs, graph, results, options, { onNodeResult, onNodeStdout });
  }

  return results;
}

module.exports = { runFlow, buildGraph, topologicalSort };
