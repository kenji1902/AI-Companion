const API_BASE = process.env.REACT_APP_API_URL || "http://localhost:5000";
const WS_BASE = process.env.REACT_APP_WS_URL || "ws://localhost:4000";

export async function saveFlow(flow) {
  const flowId = flow.id || "flow-main";
  const res = await fetch(`${API_BASE}/api/flows/${flowId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(flow),
  });
  if (!res.ok) throw new Error(`Save failed: ${res.status}`);
  return res.json();
}

export async function loadFlow(flowId) {
  const id = flowId || "flow-main";
  const res = await fetch(`${API_BASE}/api/flows/${id}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Load failed: ${res.status}`);
  return res.json();
}

/**
 * List all saved flows (id and name only).
 */
export async function listFlows() {
  const res = await fetch(`${API_BASE}/api/flows`);
  if (!res.ok) throw new Error(`List flows failed: ${res.status}`);
  return res.json();
}

/**
 * Load a specific flow by its ID.
 */
export async function loadFlowById(flowId) {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Load flow '${flowId}' failed: ${res.status}`);
  return res.json();
}

/**
 * Delete a flow by its ID.
 */
export async function deleteFlowById(flowId) {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}`, {
    method: "DELETE",
  });
  if (!res.ok && res.status !== 404) throw new Error(`Delete flow '${flowId}' failed: ${res.status}`);
  return res.json();
}

/**
 * Fetch available audio, camera, and monitor devices from the backend.
 */
export async function fetchDevices() {
  const res = await fetch(`${API_BASE}/api/devices`);
  if (!res.ok) throw new Error(`Device list failed: ${res.status}`);
  return res.json();
}

/**
 * Execute a single node on the backend with resolved inputs.
 */
export async function executeNode(nodeId, nodeType, nodeLabel, inputs, config) {
  const res = await fetch(`${API_BASE}/api/node/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      node_id: nodeId,
      node_type: nodeType,
      node_label: nodeLabel,
      inputs,
      config,
    }),
  });
  if (!res.ok) throw new Error(`Execute failed: ${res.status}`);
  return res.json();
}

/**
 * Execute a transform node with streaming stdout via SSE.
 * Returns a ReadableStream-like object:
 *   - onStdout(line)  - called for each stdout line as it's produced
 *   - onResult(result) - called once with the final execution result
 *   - onError(err)     - called if something fails
 *
 * Falls back to regular executeNode if the server doesn't support streaming.
 */
export function executeNodeStream(nodeId, nodeType, nodeLabel, inputs, config) {
  const callbacks = { onStdout: () => { }, onResult: () => { }, onError: () => { } };

  const run = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/node/execute-stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          node_id: nodeId,
          node_type: nodeType,
          node_label: nodeLabel,
          inputs,
          config,
        }),
      });

      if (!res.ok) {
        // Fallback to regular execution
        const result = await executeNode(nodeId, nodeType, nodeLabel, inputs, config);
        callbacks.onResult(result);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        console.log(buffer);
        // Parse SSE messages
        const lines = buffer.split("\n");
        buffer = lines.pop() || ""; // keep incomplete line

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const msg = JSON.parse(line.slice(6));
              if (msg.type === "stdout") {
                callbacks.onStdout(msg.line);
              } else if (msg.type === "result") {
                callbacks.onResult(msg.data);
              }
            } catch (e) {
              // skip unparseable messages
            }
          }
        }
      }
    } catch (err) {
      // Fallback: try regular execute
      try {
        const result = await executeNode(nodeId, nodeType, nodeLabel, inputs, config);
        callbacks.onResult(result);
      } catch (err2) {
        callbacks.onError(err2);
      }
    }
  };

  run();

  return {
    onStdout: (cb) => { callbacks.onStdout = cb; },
    onResult: (cb) => { callbacks.onResult = cb; },
    onError: (cb) => { callbacks.onError = cb; },
  };
}

/**
 * Execute an entire flow on the backend.
 * The backend handles graph resolution, parallel branches, and merge nodes.
 * Streams results via SSE.
 *
 * @param {string} startNodeId
 * @param {object[]} nodes - Serialized FlowNode[] (from serializeFlow)
 * @param {object[]} edges - FlowEdge[]
 * @param {object} [options] - { skipMap?: {} }
 * @returns {object} - { onNodeResult, onComplete, onError, onOrder }
 */
export function executeFlow(startNodeId, nodes, edges, options = {}) {
  const callbacks = {
    onOrder: () => { },
    onNodeStart: () => { },
    onNodeResult: () => { },
    onStdout: () => { },
    onTts: () => { },
    onComplete: () => { },
    onError: () => { },
  };

  const run = async () => {
    try {
      console.log("Starting at Node ID: ", startNodeId)
      const res = await fetch(`${API_BASE}/api/flow/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_node_id: startNodeId,
          nodes,
          edges,
          options,
        }),
      });

      if (!res.ok) {
        callbacks.onError(new Error(`Flow run failed: ${res.status}`));
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) {
          console.log("[SSE] Stream done (reader closed)");
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const msg = JSON.parse(line.slice(6));
              console.log(`[SSE] event: ${msg.type}`, msg.type === "node_result" ? { node_id: msg.data?.node_id, outputs: msg.data?.outputs } : msg.data);
              switch (msg.type) {
                case "order":
                  callbacks.onOrder(msg.data);
                  break;
                case "node_start":
                  callbacks.onNodeStart(msg.data.node_id);
                  break;
                case "node_result":
                  callbacks.onNodeResult(msg.data);
                  break;
                case "stdout":
                  callbacks.onStdout(msg.data.node_id, msg.data.line);
                  break;
                case "tts":
                  console.log(msg.data.token);
                  callbacks.onTts(msg.data.node_id, msg.data.token, msg.data.model, msg.data.voice);
                  break;
                case "complete":
                  callbacks.onComplete();
                  break;
                case "error":
                  callbacks.onError(new Error(msg.data.error));
                  break;
              }
            } catch (e) {
              // skip unparseable
            }
          }
        }
      }
    } catch (err) {
      callbacks.onError(err);
    }
  };

  run();

  return {
    onOrder: (cb) => { callbacks.onOrder = cb; },
    onNodeStart: (cb) => { callbacks.onNodeStart = cb; },
    onNodeResult: (cb) => { callbacks.onNodeResult = cb; },
    onStdout: (cb) => { callbacks.onStdout = cb; },
    onTts: (cb) => { callbacks.onTts = cb; },
    onComplete: (cb) => { callbacks.onComplete = cb; },
    onError: (cb) => { callbacks.onError = cb; },
  };
}

/**
 * Connect to the WebSocket for real-time collaboration.
 * Calls onFlow(flowDocument) whenever a new flow is received from another user.
 * Returns { close } for cleanup.
 */
export function connectFlowWS(onFlow) {
  let ws = null;
  let reconnectTimer = null;
  let closed = false;

  function connect() {
    if (closed) return;

    const url = `${WS_BASE}/ws`;

    try {
      ws = new WebSocket(url);
    } catch (err) {
      console.warn("WS: connection failed", err);
      if (!closed) reconnectTimer = setTimeout(connect, 3000);
      return;
    }

    ws.onopen = () => {
      console.log("WS: connected to", url);
    };

    ws.onmessage = (event) => {
      try {
        const flow = JSON.parse(event.data);
        onFlow(flow);
      } catch (err) {
        console.warn("WS: invalid flow data", err);
      }
    };

    ws.onclose = () => {
      console.log("WS: disconnected, reconnecting...");
      if (!closed) {
        reconnectTimer = setTimeout(connect, 3000);
      }
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  connect();

  return {
    close: () => {
      closed = true;
      clearTimeout(reconnectTimer);
      ws?.close();
    },
  };
}
