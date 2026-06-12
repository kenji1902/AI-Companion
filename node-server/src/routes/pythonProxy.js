/**
 * Proxy routes — forward flow execution and node execution to the Python server.
 * During prototyping, React talks to Node.js which proxies to Python.
 * When the frontend is removed, clients talk to Python directly.
 */

const express = require("express");
const router = express.Router();
const PYTHON_URL = process.env.PYTHON_SERVER_URL || "http://localhost:5000";

/**
 * POST /api/python/flow/run — Run a flow (forward to Python).
 */
router.post("/flow/run", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/flow/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
    });

    // Stream the SSE response back to the client
    res.setHeader("Content-Type", "text/event-stream");
    res.setHeader("Cache-Control", "no-cache");
    res.setHeader("X-Accel-Buffering", "no");
    res.setHeader("Connection", "keep-alive");

    response.body.on("data", (chunk) => {
      res.write(chunk.toString());
    });

    response.body.on("end", () => {
      res.end();
    });

    response.body.on("error", (err) => {
      console.error("Proxy stream error:", err.message);
      res.end();
    });
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * POST /api/python/node/execute — Execute a single node (forward to Python).
 */
router.post("/node/execute", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/node/execute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
    });
    const data = await response.json();
    res.json(data);
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * POST /api/python/node/execute-stream — Execute a node with streaming (forward to Python).
 */
router.post("/node/execute-stream", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/node/execute-stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
    });

    res.setHeader("Content-Type", "text/event-stream");
    res.setHeader("Cache-Control", "no-cache");
    res.setHeader("X-Accel-Buffering", "no");
    res.setHeader("Connection", "keep-alive");

    response.body.on("data", (chunk) => {
      res.write(chunk.toString());
    });

    response.body.on("end", () => {
      res.end();
    });

    response.body.on("error", (err) => {
      console.error("Proxy stream error:", err.message);
      res.end();
    });
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * GET /api/python/flows — List flows.
 */
router.get("/flows", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/flows`);
    const data = await response.json();
    res.json(data);
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * GET /api/python/flows/:id — Get a flow.
 */
router.get("/flows/:id", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/flows/${req.params.id}`);
    const data = await response.json();
    res.json(data);
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * POST /api/python/flows/:id — Save a flow.
 */
router.post("/flows/:id", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/flows/${req.params.id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
    });
    const data = await response.json();
    res.json(data);
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

/**
 * DELETE /api/python/flows/:id — Delete a flow.
 */
router.delete("/flows/:id", async (req, res) => {
  try {
    const response = await fetch(`${PYTHON_URL}/api/flows/${req.params.id}`, {
      method: "DELETE",
    });
    const data = await response.json();
    res.json(data);
  } catch (err) {
    res.status(502).json({ error: `Proxy error: ${err.message}` });
  }
});

module.exports = router;
