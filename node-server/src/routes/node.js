/**
 * Node execution routes — execute nodes and stream results.
 */
const express = require("express");
const router = express.Router();
const { getExecutor } = require("../executors");

/**
 * POST /api/node/execute — Execute a single node with resolved inputs.
 */
router.post("/execute", async (req, res) => {
  const body = req.body;
  if (!body) {
    return res.status(400).json({ error: "No data provided" });
  }

  const nodeId = body.node_id || "unknown";
  const nodeType = body.node_type || "";
  const nodeLabel = body.node_label || nodeType;
  const inputs = body.inputs || {};
  const config = body.config || {};

  const executor = getExecutor(nodeType);

  if (!executor) {
    return res.json({
      node_id: nodeId,
      node_label: nodeLabel,
      node_type: nodeType,
      outputs: { output: `[Error: Unknown node type: ${nodeType}]` },
      execution_log: {},
      error: `Unknown node type: ${nodeType}`,
    });
  }

  try {
    const result = await executor.execute(inputs, config);
    return res.json({
      node_id: nodeId,
      node_label: nodeLabel,
      node_type: nodeType,
      outputs: result.outputs || {},
      execution_log: result.log || {},
      error: result.error || null,
    });
  } catch (e) {
    return res.json({
      node_id: nodeId,
      node_label: nodeLabel,
      node_type: nodeType,
      outputs: { output: `[Error: ${e.message}]` },
      execution_log: {},
      error: e.message,
    });
  }
});

/**
 * POST /api/node/execute-stream — Execute a node with streaming stdout via SSE.
 * Currently only transformNode supports streaming. Others fall back to regular execute.
 */
router.post("/execute-stream", async (req, res) => {
  const body = req.body;
  if (!body) {
    return res.status(400).json({ error: "No data provided" });
  }

  const nodeId = body.node_id || "unknown";
  const nodeType = body.node_type || "";
  const nodeLabel = body.node_label || nodeType;
  const inputs = body.inputs || {};
  const config = body.config || {};

  const executor = getExecutor(nodeType);

  if (!executor) {
    return res.json({
      node_id: nodeId,
      node_label: nodeLabel,
      node_type: nodeType,
      outputs: { output: `[Error: Unknown node type: ${nodeType}]` },
      execution_log: {},
      error: `Unknown node type: ${nodeType}`,
    });
  }

  // Set SSE headers
  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache");
  res.setHeader("X-Accel-Buffering", "no");
  res.setHeader("Connection", "keep-alive");

  // Use streaming if the executor supports it (transform node)
  if (typeof executor._executeStream === "function") {
    executor._executeStream(inputs, config, {
      onStdout(line) {
        res.write(`data: ${JSON.stringify({ type: "stdout", line })}\n\n`);
      },
      onResult(result) {
        const payload = {
          node_id: nodeId,
          node_label: nodeLabel,
          node_type: nodeType,
          outputs: result.outputs || {},
          execution_log: result.log || {},
          error: result.error || null,
        };
        res.write(`data: ${JSON.stringify({ type: "result", data: payload })}\n\n`);
        res.end();
      },
      onError(err) {
        res.write(
          `data: ${JSON.stringify({
            type: "result",
            data: {
              node_id: nodeId,
              node_label: nodeLabel,
              node_type: nodeType,
              outputs: { output: `[Error: ${err.message}]` },
              execution_log: {},
              error: err.message,
            },
          })}\n\n`
        );
        res.end();
      },
    });
    return;
  }

  // Fallback for non-streaming executors: execute and send result at once
  try {
    const result = await executor.execute(inputs, config);

    const payload = {
      node_id: nodeId,
      node_label: nodeLabel,
      node_type: nodeType,
      outputs: result.outputs || {},
      execution_log: result.log || {},
      error: result.error || null,
    };

    // Send stdout if present
    const stdoutLines = result.log?.stdout || "";
    if (stdoutLines) {
      for (const line of stdoutLines.split("\n")) {
        if (line) {
          res.write(`data: ${JSON.stringify({ type: "stdout", line })}\n\n`);
        }
      }
    }

    res.write(`data: ${JSON.stringify({ type: "result", data: payload })}\n\n`);
    res.end();
  } catch (e) {
    res.write(
      `data: ${JSON.stringify({
        type: "result",
        data: {
          node_id: nodeId,
          node_label: nodeLabel,
          node_type: nodeType,
          outputs: { output: `[Error: ${e.message}]` },
          execution_log: {},
          error: e.message,
        },
      })}\n\n`
    );
    res.end();
  }
});

/**
 * POST /api/chat — Chat with AI companion (placeholder).
 */
router.post("/chat", (req, res) => {
  const message = req.body?.message || "";
  const conversationId = req.body?.conversation_id;
  res.json({
    reply: `Echo from AI companion: ${message}`,
    conversation_id: conversationId,
  });
});

/**
 * POST /api/node/process — Process a pipeline node (placeholder).
 */
router.post("/process", (req, res) => {
  const nodeType = req.body?.node_type;
  const inputs = req.body?.inputs || {};
  res.json({
    node_type: nodeType,
    output: { result: `Processed ${nodeType} with inputs ${JSON.stringify(inputs)}` },
  });
});

module.exports = router;
