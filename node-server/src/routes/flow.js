/**
 * Flow routes — save, load, and broadcast flow documents.
 */
const express = require("express");
const router = express.Router();
const { loadFlow, saveFlow } = require("../flowStore");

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

module.exports = router;
