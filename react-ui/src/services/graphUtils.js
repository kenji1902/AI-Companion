/**
 * Graph utilities for building adjacency structures and topological ordering.
 */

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
 * Topological sort from a start node, collecting upstream dependencies first.
 * Returns an array of node IDs in execution order.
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
