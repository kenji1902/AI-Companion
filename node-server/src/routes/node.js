/**
 * Node execution routes — execute nodes and stream results.
 */
const express = require("express");
const router = express.Router();
const { getExecutor } = require("../executors");
const { reactiveEngine } = require("../reactiveEngine");
const { loadFlow } = require("../flowStore");
const { broadcastFlow } = require("../wsClients");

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

// ─── Reactive cascade helpers ────────────────────────────────────────

// Track which nodes are currently executing to prevent recursive re-execution
const currentlyExecuting = new Set();

/**
 * Always execute all upstream nodes (unless already executing) and resolve
 * their latest outputs as inputs. If an upstream node is currently executing,
 * use its latest intermediate output from the reactive engine instead.
 */
async function resolveInputsForNode(nodeId, flow, sseRes) {
  const nodes = flow.nodes || [];
  const edges = flow.edges || [];
  const node = nodes.find((n) => n.id === nodeId);
  if (!node) return {};

  const inputs = {};
  const upstreamEdges = edges.filter((e) => e.target === nodeId);

  for (const edge of upstreamEdges) {
    // If upstream node is already executing, use the latest intermediate output
    if (currentlyExecuting.has(edge.source)) {
      const latestOutputs = reactiveEngine.getLastOutputs(edge.source);
      if (latestOutputs && Object.keys(latestOutputs).length > 0) {
        const sourceHandle = edge.sourceHandle || "output";
        let sourceValue = resolveSourceValue(latestOutputs, sourceHandle);
        const targetHandle = edge.targetHandle;
        const inputName = mapTargetToInput(targetHandle);
        inputs[inputName] = sourceValue;
      }
      continue;
    }

    // Otherwise, execute upstream fresh
    await executeAndCascade(edge.source, flow, sseRes);

    // Read the outputs after execution
    const freshOutputs = reactiveEngine.getLastOutputs(edge.source);
    if (!freshOutputs || Object.keys(freshOutputs).length === 0) {
      continue;
    }

    const sourceHandle = edge.sourceHandle || "output";
    let sourceValue = resolveSourceValue(freshOutputs, sourceHandle);
    const targetHandle = edge.targetHandle;
    const inputName = mapTargetToInput(targetHandle);
    inputs[inputName] = sourceValue;
  }

  return inputs;
}

/** Resolve an output value from cached outputs using the handle name. */
function resolveSourceValue(sourceOutputs, sourceHandle) {
  // Try the exact handle name first (e.g. "out-out1"), then the bare name
  const outName = sourceHandle.startsWith("out-") ? sourceHandle.slice(4) : sourceHandle;
  return sourceOutputs[sourceHandle] !== undefined
    ? sourceOutputs[sourceHandle]
    : (sourceOutputs[outName] !== undefined
      ? sourceOutputs[outName]
      : (sourceOutputs["output"] ?? sourceOutputs["result"]));
}

/** Map a target handle (e.g. "var-var1") to a clean input name. */
function mapTargetToInput(targetHandle) {
  const VAR_PREFIX = "var-";
  return targetHandle && targetHandle.startsWith(VAR_PREFIX)
    ? targetHandle.slice(VAR_PREFIX.length)
    : (targetHandle || "input");
}

/**
 * Execute a single node and cascade reactively to downstream nodes.
 * Streams results via SSE.
 * If the executor supports streaming (_executeStream), intermediate outputs
 * also trigger reactive cascades during execution.
 *
 * WARNING: This function is recursive. The `currentlyExecuting` guard prevents
 * re-entering for the same node (e.g., when upstream resolves inputs and
 * triggers executeAndCascade on the same node again). Downstream cascades
 * from intermediate outputs are NOT guarded — they are intentionally
 * fire-and-forget so each intermediate value can run even if a prior
 * downstream execution is still in progress.
 */
async function executeAndCascade(nodeId, flow, sseRes) {
  // Prevent recursive re-execution of the same node — only after it has
  // started executing (after resolving inputs), not while it's waiting for upstream
  const nodes = flow.nodes || [];
  const edges = flow.edges || [];
  const node = nodes.find((n) => n.id === nodeId);
  if (!node) return;

  const nodeType = node.type;
  const nodeLabel = node.label || node.data?.label || nodeType;
  const executor = getExecutor(nodeType);
  if (!executor) return;

  // Build config from the node — backend store puts config at top level,
  // but the frontend ReactFlow format nests it under data.config.
  const nodeConfig = node.data?.config || node.config || {};
  const config = executor.buildConfig ? executor.buildConfig(node) : nodeConfig;
  const inputs = await resolveInputsForNode(nodeId, flow, sseRes);

  // Now we truly start executing this node — mark it to prevent recursion
  if (currentlyExecuting.has(nodeId)) return;
  currentlyExecuting.add(nodeId);

  let result;

  // If streaming is supported, use it to catch intermediate outputs
  if (typeof executor._executeStream === "function") {
    await new Promise((resolve, reject) => {
      executor._executeStream(inputs, config, {
        onStdout(line) {
          if (sseRes) {
            sseRes.write(`data: ${JSON.stringify({ type: "stdout", node_id: nodeId, line })}\n\n`);
          }
        },
        onOutput(data) {
          // Intermediate output change during execution — cascade reactively
          const outputs = data.outputs || {};
          const downstream = reactiveEngine.onNodeExecuted(nodeId, outputs, nodes, edges);
          if (sseRes && outputs && Object.keys(outputs).length > 0) {
            // Send intermediate result
            const payload = {
              node_id: nodeId,
              node_label: nodeLabel,
              node_type: nodeType,
              outputs,
              execution_log: {},
              error: null,
              _intermediate: true,
            };
            sseRes.write(`data: ${JSON.stringify({ type: "result", data: payload })}\n\n`);
          }
          // Cascade to downstream nodes — each intermediate value triggers
          // a fresh downstream execution, even if prior ones are still running
          for (const downstreamId of downstream) {
            executeAndCascade(downstreamId, flow, sseRes);
          }
        },
        onResult(res) {
          result = {
            outputs: res.outputs || {},
            log: res.log || {},
            error: res.error || null,
          };
          resolve();
        },
        onError(err) {
          result = {
            outputs: {},
            log: {},
            error: err.message,
          };
          resolve(); // Resolve with error rather than rejecting
        },
      });
    });
  } else {
    // Fallback for non-streaming executors
    try {
      result = await executor.execute(inputs, config);
    } catch (err) {
      result = {
        outputs: {},
        log: {},
        error: err.message,
      };
    }
  }

  if (!result) return;

  const payload = {
    node_id: nodeId,
    node_label: nodeLabel,
    node_type: nodeType,
    outputs: result.outputs || {},
    execution_log: result.log || {},
    error: result.error || null,
  };

  // Send final result via SSE
  if (sseRes) {
    sseRes.write(`data: ${JSON.stringify({ type: "result", data: payload })}\n\n`);
  }

  // Update reactive engine and cascade downstream (final outputs)
  const downstream = reactiveEngine.onNodeExecuted(nodeId, result.outputs || {}, nodes, edges);

  // Broadcast updated flow to WebSocket clients
  try {
    const updatedFlow = loadFlow(flow.id || "flow-main");
    if (updatedFlow) broadcastFlow(updatedFlow);
  } catch {}

  // Recurse for each downstream node
  for (const downstreamId of downstream) {
    await executeAndCascade(downstreamId, flow, sseRes);
  }

  // Clean up the execution tracker
  currentlyExecuting.delete(nodeId);
}

/**
 * POST /api/node/reactive-execute — Execute a node and cascade reactively.
 *
 * When a node is triggered (e.g., user edits an input node),
 * this endpoint:
 *   1. Loads the current flow
 *   2. Resolves inputs for the triggered node
 *   3. Executes it
 *   4. Checks if reactive outputs changed
 *   5. If so, cascades to downstream nodes
 *   6. Streams all results via SSE
 */
router.post("/reactive-execute", async (req, res) => {
  const body = req.body;
  const nodeId = body?.node_id;
  if (!nodeId) {
    return res.status(400).json({ error: "Missing node_id" });
  }

  const flow = loadFlow(body?.flow_id || "flow-main");
  if (!flow) {
    return res.status(404).json({ error: "Flow not found" });
  }

  // Set SSE headers
  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache");
  res.setHeader("X-Accel-Buffering", "no");
  res.setHeader("Connection", "keep-alive");

  await executeAndCascade(nodeId, flow, res);
  res.end();
});

module.exports = router;
