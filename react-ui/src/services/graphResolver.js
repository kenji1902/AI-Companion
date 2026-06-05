/**
 * Walk the flow graph upstream from a starting node,
 * resolve all inputs by traversing edges backward,
 * then execute each node on the backend.
 *
 * Parallel Execution (Splitter + Join):
 *   - SplitterNode: fans out to multiple downstream branches.
 *     All branches receive the same input and run concurrently via Promise.all.
 *   - JoinNode: waits for ALL upstream branches to complete,
 *     then runs user code to merge results.
 *
 * Execution order: topological sort (upstream-first) ensures dependencies
 * are resolved. Branches after a splitter are detected and executed in parallel.
 * Join nodes naturally come after all their upstream branches in the sort.
 */

import { executors } from "../nodes";

const VAR_PREFIX = "var-";

/**
 * Run the pipeline starting from `startNodeId`.
 */
export async function runFromNode(startNodeId, nodes, edges, options = {}, callbacks = {}) {
  const { cache = {}, skipMap = {} } = options;
  const { onNodeStart, onNodeResult, onNodeStdout } = callbacks;
  const graph = buildGraph(nodes, edges);
  const executionOrder = topologicalSort(startNodeId, graph);
  const results = {};

    // First pass: execute all non-join nodes in topological order.
  // Splitter nodes trigger parallel branch execution.
  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node) continue;

    const nodeType = node.type;

    // Skip join nodes — handled in second pass after all branches finish
    if (nodeType === "joinNode") continue;

    // Check if this node is part of a parallel branch (already handled by executeParallelBranches)
    if (isPartOfBranch(nodeId, graph)) continue;

    // Resolve inputs from upstream results
    const resolvedInputs = resolveInputs(nodeId, graph, results);

    await executeSingleNode(nodeId, node, resolvedInputs, graph, results, nodes, options, callbacks, false);

    // If this is a splitter, find and execute downstream branches in parallel
    if (nodeType === "splitterNode") {
      await executeParallelBranches(nodeId, graph, nodes, results, options, callbacks);
    }
  }

  // Second pass: execute join nodes (all upstream branches are done)
  for (const nodeId of executionOrder) {
    const node = nodes.find((n) => n.id === nodeId);
    if (!node || node.type !== "joinNode") continue;

    // Resolve inputs from ALL upstream branch results
    const resolvedInputs = resolveAllInputs(nodeId, graph, results);
    await executeSingleNode(nodeId, node, resolvedInputs, graph, results, nodes, options, callbacks, true);
  }

  // Clear running state at the end
  onNodeStart?.(null);

  return executionOrder;
}

/**
 * Execute a single node and store the result.
 *
 * @param {string} nodeId
 * @param {object} node - The node object
 * @param {object} resolvedInputs - Resolved input values
 * @param {object} graph - Graph adjacency
 * @param {object} results - Results accumulator
 * @param {object[]} allNodes - All nodes
 * @param {object} options - { cache, skipMap }
 * @param {object} callbacks - { onNodeStart, onNodeResult, onNodeStdout }
 * @param {boolean} [bypassSkip=false] - If true, execute even if cached/skipped
 */
async function executeSingleNode(nodeId, node, resolvedInputs, graph, results, allNodes, options, callbacks, bypassSkip = false) {
  const nodeType = node.type;
  const nodeLabel = node.data?.label || nodeType;
  const executor = executors[nodeType];
  const { cache = {}, skipMap = {} } = options || {};
  const { onNodeStart, onNodeResult, onNodeStdout } = callbacks || {};

  onNodeStart?.(nodeId);

  // Check skip map (unless bypassing)
  if (!bypassSkip && skipMap[nodeId] && cache[nodeId]) {
    const cachedResult = cache[nodeId];
    const skipResult = { ...cachedResult, _skipped: true };
    results[nodeId] = skipResult;
    onNodeResult?.(skipResult);
    return;
  }

  const config = executor?.buildConfig?.(node) || {};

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

/**
 * Execute all downstream branches from a splitter node in parallel.
 * Each branch consists of nodes that are reachable via a single output handle path.
 */
async function executeParallelBranches(splitterNodeId, graph, allNodes, results, options, callbacks) {
  const splitterEntry = graph[splitterNodeId];
  if (!splitterEntry) return;

  // Group downstream edges by source handle (each handle = 1 branch)
  const branchesByHandle = {};
  for (const edge of splitterEntry.downstream) {
    const handle = edge.sourceHandle || "default";
    if (!branchesByHandle[handle]) branchesByHandle[handle] = [];
    branchesByHandle[handle].push(edge);
  }

  // Build each branch path
  const branchPromises = Object.values(branchesByHandle).map((edges) => {
    return executeBranchPath(edges, graph, allNodes, results, options, callbacks);
  });

  // Run all branches in parallel
  await Promise.all(branchPromises);
}

/**
 * Walk a single branch downstream and execute all nodes in sequence.
 * Stops at a join node (join is handled in the second pass).
 */
async function executeBranchPath(startEdges, graph, allNodes, results, options, callbacks) {
  const visited = new Set();

  async function walkAndExecute(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);

    const node = allNodes.find((n) => n.id === nodeId);
    if (!node) return;

    const nodeType = node.type;

    // Stop at join nodes — they're handled in the second pass
    if (nodeType === "joinNode") return;

    // Also stop at splitter nodes — they'd be handled separately
    if (nodeType === "splitterNode") return;

        // Resolve inputs for this node
    const branchInputs = resolveInputs(nodeId, graph, results);

    // Execute the node
    await executeSingleNode(nodeId, node, branchInputs, graph, results, allNodes, options, callbacks, false);

    // Walk further downstream
    const entry = graph[nodeId];
    if (entry) {
      for (const edge of entry.downstream) {
        await walkAndExecute(edge.target);
      }
    }
  }

  // Start walking from each starting edge's target
  for (const edge of startEdges) {
    await walkAndExecute(edge.target);
  }
}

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
 * Standard version — maps each upstream edge's output to the target handle name.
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
    const inputName = targetHandle.startsWith(VAR_PREFIX)
      ? targetHandle.slice(VAR_PREFIX.length)
      : targetHandle;

    inputs[inputName] = sourceValue;
  }

  return inputs;
}

/**
 * Check if a node is part of a parallel branch (downstream of a splitter).
 * These nodes are executed by executeParallelBranches, not the main loop.
 */
function isPartOfBranch(nodeId, graph) {
  const entry = graph[nodeId];
  if (!entry) return false;

    // Walk upstream to see if we hit a splitter node
  // without crossing a join node (join separates branches from main flow)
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
      // If we hit a splitter, this node is part of a branch
      if (srcType === "splitterNode") return true;
      // If we hit a join, stop — don't cross it (join merges branches)
      if (srcType === "joinNode") return false;
      if (walkUpstream(edge.source)) return true;
    }
    return false;
  }

  // First check: see if any upstream path goes through a splitter
  // without crossing a join
  return walkUpstream(nodeId);
}

/**
 * Resolve ALL input values for a join node from upstream results.
 * Waits for all upstream branches to have results.
 */
function resolveAllInputs(nodeId, graph, results) {
  const entry = graph[nodeId];
  if (!entry) return {};
  const inputs = {};

  // Collect ALL upstream edge results (join can have multiple upstream branches)
  const upstreamEdges = entry.upstream;
  if (upstreamEdges.length === 0) return {};

  for (const edge of upstreamEdges) {
    const sourceResult = results[edge.source];
    if (!sourceResult) {
      // Branch hasn't finished yet — return empty to signal not ready
      return {};
    }

    const sourceOutputs = sourceResult.outputs || {};
    // For join nodes, pass the entire output object as the input for each branch
    const sourceValue = sourceOutputs[edge.sourceHandle] || sourceOutputs["output"] || sourceOutputs["result"] || sourceOutputs;

    const targetHandle = edge.targetHandle;
    const inputName = targetHandle.startsWith(VAR_PREFIX)
      ? targetHandle.slice(VAR_PREFIX.length)
      : targetHandle;

    inputs[inputName] = sourceValue;
  }

  return inputs;
}

