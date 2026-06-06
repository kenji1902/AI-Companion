/**
 * Build a graph map from nodes and edges.
 * Returns { [nodeId]: { node, upstream: [...edges], downstream: [...edges] } }
 */
export function buildGraph(nodes, edges) {
  const graph = {};
  for (const node of nodes) {
    graph[node.id] = { node, upstream: [], downstream: [] };
  }
  for (const edge of edges) {
    if (graph[edge.source]) graph[edge.source].downstream.push(edge);
    if (graph[edge.target]) graph[edge.target].upstream.push(edge);
  }
  return graph;
}
/**
 * Find all upstream nodes from a start node.
 */
export function findUpstreamNodes(startNodeId, graph) {
  const visited = new Set();
  const stack = [startNodeId];
  while (stack.length > 0) {
    const nid = stack.pop();
    if (visited.has(nid)) continue;
    visited.add(nid);
    const entry = graph[nid];
    if (entry) {
      for (const edge of entry.upstream) {
        if (!visited.has(edge.source)) stack.push(edge.source);
      }
    }
  }
  return visited;
}

/**
 * Find all downstream nodes from a start node.
 */
export function findDownstreamNodes(startNodeId, graph) {
  const visited = new Set();
  const stack = [startNodeId];
  while (stack.length > 0) {
    const nid = stack.pop();
    if (visited.has(nid)) continue;
    visited.add(nid);
    const entry = graph[nid];
    if (entry) {
      for (const edge of entry.downstream) {
        if (!visited.has(edge.target)) stack.push(edge.target);
      }
    }
  }
  return visited;
}

/**
 * Find ALL nodes that should execute when running from startNodeId.
 *
 * Strategy:
 * 1. Walk upstream from start node to find all dependencies
 * 2. Find the roots (earliest upstream nodes with no upstream of their own)
 * 3. From each root, walk downstream to discover everything reachable
 *
 * This captures orphaned branches that split off but don't reconnect
 * to the main path downstream of the start node.
 */
export function findAllReachableNodes(startNodeId, graph) {
  // Step 1: Walk upstream from start to find all dependencies
  const upstream = findUpstreamNodes(startNodeId, graph);

  // Step 2: Find roots (nodes with no upstream edges)
  const roots = new Set();
  for (const nid of upstream) {
    const entry = graph[nid];
    if (!entry || entry.upstream.length === 0) {
      roots.add(nid);
    }
  }

  // Step 3: From each root, walk downstream to discover everything
  const allNodes = new Set();
  const stack = [...roots];
  while (stack.length > 0) {
    const nid = stack.pop();
    if (allNodes.has(nid)) continue;
    allNodes.add(nid);
    const entry = graph[nid];
    if (entry) {
      for (const edge of entry.downstream) {
        if (!allNodes.has(edge.target)) stack.push(edge.target);
      }
    }
  }
  return [...allNodes];
}

/**
 * Topological sort an arbitrary set of node IDs using Kahn's algorithm.
 * Returns them in upstream-first (dependency-first) order.
 */
export function topologicalSortSet(nodeIds, graph) {
  const nodeIdsSet = new Set(nodeIds);

  // Count in-degree (how many upstream dependencies within the set)
  const inDegree = {};
  for (const nid of nodeIdsSet) {
    inDegree[nid] = 0;
  }
  for (const nid of nodeIdsSet) {
    const entry = graph[nid];
    if (entry) {
      for (const edge of entry.upstream) {
        if (nodeIdsSet.has(edge.source)) {
          inDegree[nid] = (inDegree[nid] || 0) + 1;
        }
      }
    }
  }

  // Kahn's algorithm: start with nodes that have no upstream dependencies
  const queue = [];
  for (const [nid, deg] of Object.entries(inDegree)) {
    if (deg === 0) queue.push(nid);
  }

  const order = [];
  while (queue.length > 0) {
    const nid = queue.shift();
    order.push(nid);

    const entry = graph[nid];
    if (entry) {
      for (const edge of entry.downstream) {
        const tgt = edge.target;
        if (nodeIdsSet.has(tgt)) {
          inDegree[tgt] -= 1;
          if (inDegree[tgt] === 0) queue.push(tgt);
        }
      }
    }
  }
  return order;
}

/**
 * Full execution order from a start node.
 * Finds all reachable nodes, then returns a topological sort of that set.
 */
export function getExecutionOrder(startNodeId, graph) {
  const allNodes = findAllReachableNodes(startNodeId, graph);
  return topologicalSortSet(allNodes, graph);
}

/**
 * Topological sort from a start node, collecting upstream dependencies first.
 * @deprecated Use getExecutionOrder() instead, which also captures orphaned branches.
 */
export function topologicalSort(startNodeId, graph) {
  const visited = new Set();
  const order = [];
  function collectUpstream(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);
    const entry = graph[nodeId];
    if (!entry) return;
    for (const edge of entry.upstream) collectUpstream(edge.source);
    order.push(nodeId);
  }
  collectUpstream(startNodeId);
  return order;
}

