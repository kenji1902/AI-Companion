const API_BASE = process.env.REACT_APP_API_URL || "http://localhost:4000";
const WS_BASE = process.env.REACT_APP_WS_URL || "ws://localhost:4000";

export async function saveFlow(flow) {
  const res = await fetch(`${API_BASE}/api/flow/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(flow),
  });
  if (!res.ok) throw new Error(`Save failed: ${res.status}`);
  return res.json();
}

export async function loadFlow() {
  const res = await fetch(`${API_BASE}/api/flow/load`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Load failed: ${res.status}`);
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
  const callbacks = { onStdout: () => {}, onResult: () => {}, onError: () => {} };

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

/**
 * Execute a node reactively — runs the node and cascades to downstream
 * nodes when reactive (λ) outputs change. Streams results via SSE.
 *
 * Returns { onStdout, onResult, onError, onDone, close }.
 * `onResult` is called for EACH node in the cascade as it completes.
 * `onDone` is called when the SSE stream ends.
 */
export function reactiveExecute(nodeId, flowId = "flow-main") {
  const callbacks = { onStdout: () => {}, onResult: () => {}, onError: () => {}, onDone: () => {} };
  let aborted = false;

  const run = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/node/reactive-execute`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ node_id: nodeId, flow_id: flowId }),
      });

      if (!res.ok) {
        callbacks.onError(new Error(`Reactive execute failed: ${res.status}`));
        callbacks.onDone();
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!aborted) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const msg = JSON.parse(line.slice(6));
                            if (msg.type === "stdout") {
                callbacks.onStdout(msg.line, msg.node_id || nodeId);
              } else if (msg.type === "result") {
                callbacks.onResult(msg.data);
              }
            } catch (e) {
              // skip unparseable
            }
          }
        }
      }

      // Stream ended normally
      callbacks.onDone();
    } catch (err) {
      if (!aborted) {
        callbacks.onError(err);
        callbacks.onDone();
      }
    }
  };

  run();

  return {
    onStdout: (cb) => { callbacks.onStdout = cb; },
    onResult: (cb) => { callbacks.onResult = cb; },
    onError: (cb) => { callbacks.onError = cb; },
    onDone: (cb) => { callbacks.onDone = cb; },
    close: () => { aborted = true; },
  };
}
