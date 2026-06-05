/**
 * Flow routes — save, load, and broadcast flow documents.
 */
const express = require("express");
const router = express.Router();
const { loadFlow, saveFlow } = require("../flowStore");
const { runFlow } = require("../graphResolver");

/**
 * GET /api/flow/load — Load the saved flow document.
 */
router.get("/load", (req, res) => {
  const flow = loadFlow();
  if (!flow) {
    return res.status(404).json({ error: "No flow found" });
  }
  res.json(flow);
});

/**
 * POST /api/flow/save — Save a flow document and broadcast via WebSocket.
 */
router.post("/save", (req, res) => {
  const flow = req.body;
  if (!flow || Object.keys(flow).length === 0) {
    return res.status(400).json({ error: "No flow data provided" });
  }
  saveFlow(flow);

  // Broadcast to all connected WebSocket clients
  const { broadcastFlow } = require("../wsClients");
  broadcastFlow(flow);

  res.json({ status: "ok" });
});

/**
 * POST /api/flow/run — Execute a flow from a starting node.
 * Streams results via SSE as each node completes.
 *
 * Request body:
 * {
 *   startNodeId: string,
 *   nodes: FlowNode[],
 *   edges: FlowEdge[],
 *   options?: { skipMap?: {} }
 * }
 */
router.post("/run", async (req, res) => {
  const body = req.body;
  if (!body || !body.nodes || !body.startNodeId) {
    return res.status(400).json({ error: "Missing required fields: nodes, startNodeId" });
  }

  const { startNodeId, nodes, edges = [], options = {} } = body;

  // Set SSE headers
  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache");
  res.setHeader("X-Accel-Buffering", "no");
  res.setHeader("Connection", "keep-alive");

  // Compute and send the execution order first
  const graph = (() => {
    const g = {};
    for (const node of nodes) {
      g[node.id] = { node, upstream: [], downstream: [] };
    }
    for (const edge of edges) {
      if (g[edge.source]) g[edge.source].downstream.push(edge);
      if (g[edge.target]) g[edge.target].upstream.push(edge);
    }
    return g;
  })();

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

  res.write(`data: ${JSON.stringify({ type: "order", data: order })}\n\n`);

  try {
    await runFlow(startNodeId, nodes, edges, options, {
      onNodeStart(nodeId) {
        res.write(`data: ${JSON.stringify({ type: "node_start", data: { node_id: nodeId } })}\n\n`);
      },
      onNodeResult(result) {
        res.write(`data: ${JSON.stringify({ type: "node_result", data: result })}\n\n`);
      },
      onNodeStdout(nodeId, line) {
        res.write(`data: ${JSON.stringify({ type: "stdout", node_id: nodeId, line })}\n\n`);
      },
    });

    // Send completion
    res.write(`data: ${JSON.stringify({ type: "complete" })}\n\n`);
  } catch (err) {
    res.write(`data: ${JSON.stringify({ type: "error", data: { error: err.message } })}\n\n`);
  }

  res.end();
});

module.exports = router;
