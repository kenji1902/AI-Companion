/**
 * WebSocket client management for flow sync.
 * Tracks connected WebSocket clients and broadcasts flow updates.
 */
const connectedClients = new Set();

/**
 * Register a WebSocket client for flow broadcasts.
 */
function addClient(ws) {
  connectedClients.add(ws);
}

/**
 * Unregister a WebSocket client.
 */
function removeClient(ws) {
  connectedClients.delete(ws);
}

/**
 * Broadcast a flow document to all connected clients.
 */
function broadcastFlow(flow) {
  const payload = JSON.stringify(flow);
  const stale = new Set();

  for (const client of connectedClients) {
    try {
      client.send(payload);
    } catch {
      stale.add(client);
    }
  }

  for (const client of stale) {
    connectedClients.delete(client);
  }
}

module.exports = { addClient, removeClient, broadcastFlow };
