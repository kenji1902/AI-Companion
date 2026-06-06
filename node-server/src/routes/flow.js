/**
 * Flow routes — WebSocket broadcast only.
 * Save/load now goes through Python via the proxy.
 * This file kept for future WebSocket broadcast needs.
 */
const express = require("express");
const router = express.Router();

/**
 * POST /api/flow/save — Broadcast a flow to all WebSocket clients.
 */
router.post("/save", (req, res) => {
  const flow = req.body;
  if (!flow || Object.keys(flow).length === 0) {
    return res.status(400).json({ error: "No flow data provided" });
  }

  // Broadcast to all connected WebSocket clients
  const { broadcastFlow } = require("../wsClients");
  broadcastFlow(flow);

  res.json({ status: "ok" });
});

module.exports = router;
