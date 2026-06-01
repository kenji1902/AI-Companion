# WebSocket Real-Time Sync

## Overview

When one user saves a flow, the Flask server broadcasts the updated FlowDocument to **all other connected WebSocket clients**. This means edits appear live in other browser tabs or other users' browsers.

```
User A                         Flask Server                   User B
  │                              │                              │
  │── POST /api/flow/save ──────→│                              │
  │    (writes to SQLite)        │                              │
  │                              │── ws://server/ws ───────────→│
  │                              │    (broadcast flow JSON)     │
  │                              │                              │
  │                              │                              │←── deserializeFlow()
  │                              │                              │── setNodes() / setEdges()
  │                              │                              │── canvas updates live
```

## Connection Details

**Endpoint:** `ws://localhost:5000/ws`

**Frontend:** `react-ui/src/services/api.js` → `connectFlowWS(onFlow)`

```javascript
export function connectFlowWS(onFlow) {
  let ws = null;
  let reconnectTimer = null;
  let closed = false;

  function connect() {
    if (closed) return;
    const url = `${WS_BASE}/ws`;   // e.g. ws://localhost:5000/ws

    try {
      ws = new WebSocket(url);
    } catch (err) {
      console.warn("WS: connection failed", err);
      if (!closed) reconnectTimer = setTimeout(connect, 3000);
      return;
    }

    ws.onmessage = (event) => {
      try {
        const flow = JSON.parse(event.data);
        onFlow(flow);   // ← calls handleRemoteFlow() in App.js
      } catch (err) {
        console.warn("WS: invalid flow data", err);
      }
    };

    ws.onclose = () => {
      if (!closed) reconnectTimer = setTimeout(connect, 3000);
    };

    ws.onerror = () => { ws?.close(); };
  }

  connect();
  return { close: () => { closed = true; clearTimeout(reconnectTimer); ws?.close(); } };
}
```

## Auto-Reconnect

If the WebSocket disconnects (server restart, network blip):
1. `onclose` fires
2. `connect()` is called again after 3 seconds
3. The cycle repeats until either the connection succeeds or `close()` is called

## Backend (Flask)

**File:** `python-server/ai_companion/routes.py`

### Connection Tracking

```python
connected_clients = set()

def register_ws(sock: Sock):
    @sock.route("/ws")
    def flow_ws(ws):
        connected_clients.add(ws)
        try:
            while True:
                data = ws.receive()   # Keep-alive: blocks until disconnect
                if data is None:
                    break
        except Exception:
            pass
        finally:
            connected_clients.discard(ws)
```

### Broadcasting

```python
def _broadcast_flow(flow):
    payload = json.dumps(flow)
    stale = set()
    for client in connected_clients:
        try:
            client.send(payload)
        except Exception:
            stale.add(client)          # Mark disconnected clients
    connected_clients.difference_update(stale)  # Clean up stale entries
```

`_broadcast_flow()` is called **after every successful save** in the `save_flow` route.

## Conflict Prevention

### The Problem

If two users edit simultaneously, a remote update could overwrite local changes a user is actively making.

### The Solution: `localEditRef`

```javascript
const localEditRef = useRef(false);

// When user starts editing:
triggerSave()  →  localEditRef.current = true (for 1 second)

// When save completes:
doSave()  →  .finally(() => localEditRef.current = false)

// When a remote update arrives:
handleRemoteFlow(flow) {
  if (localEditRef.current) return;  // Don't overwrite user's work
  setNodes(remoteNodes);
  setEdges(remoteEdges);
}
```

This means:
- If User A is typing, and User B saves, User A won't see the update until their save completes
- Once the save finishes, `localEditRef` clears, and the next broadcast from User B will be applied
- In practice, the debounce + network latency means conflicts are very rare

## Flow of a Remote Update

```
1. User B's save reaches Flask
2. Flask writes to SQLite
3. Flask calls _broadcast_flow(flowDocument)
4. User A's WebSocket receives the JSON
5. ws.onmessage fires → onFlow(flow) called
6. handleRemoteFlow(flow) checks localEditRef
7. If false: deserializeFlow(flow) → setNodes() / setEdges() → canvas re-renders
```

## Error Handling

- If broadcast fails for a client (disconnected), it's removed from `connected_clients`
- If the WS endpoint receives invalid JSON, the frontend logs a warning and ignores it
- If the WS URL is unreachable (server not running), the frontend retries every 3 seconds
- The save still works via HTTP even if the WebSocket is disconnected
