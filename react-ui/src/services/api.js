const API_BASE = process.env.REACT_APP_API_URL || "http://localhost:5000";
const WS_BASE = process.env.REACT_APP_WS_URL || "ws://localhost:5000";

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
