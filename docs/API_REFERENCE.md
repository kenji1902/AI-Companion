# API Reference

## Node.js Server (:4000)

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/api/ai/:endpoint` | POST | Proxies to Flask AI server |

## Flask Server (:5000)

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check — returns `{ "status": "ok", "service": "ai-companion" }` |
| `/api/flow/save` | POST | Save the current flow to SQLite & broadcast via WebSocket |
| `/api/flow/load` | GET | Load the most recently saved flow from SQLite |
| `/api/chat` | POST | Chat with the AI companion (placeholder) |
| `/api/node/process` | POST | Process a node in the pipeline (placeholder) |
| `/ws` | WebSocket | Real-time flow sync (receives flow updates from other users) |

---

## POST /api/flow/save

**Request body:** FlowDocument JSON (see [FLOW_SCHEMA.md](./FLOW_SCHEMA.md))

```json
{
  "id": "flow-main",
  "name": "Main Flow",
  "version": "1.0",
  "nodes": [],
  "edges": []
}
```

**Response (200):**
```json
{ "status": "ok" }
```

**Response (400):**
```json
{ "error": "No flow data provided" }
```

**Side effects:**
1. Writes to SQLite (`INSERT ... ON CONFLICT DO UPDATE`)
2. Broadcasts the flow JSON to all connected WebSocket clients

---

## GET /api/flow/load

**Response (200):** Full FlowDocument JSON

**Response (404):**
```json
{ "error": "No flow found" }
```

---

## WS /ws (WebSocket)

**Protocol:** The server sends complete FlowDocument JSON messages to all connected clients whenever a save occurs.

**Direction:** Server → Client only (client does not send messages to the WS).

**Message format:**
```json
{
  "id": "flow-main",
  "name": "Main Flow",
  "version": "1.0",
  "nodes": [ ... ],
  "edges": [ ... ]
}
```

**Keep-alive:** The server blocks on `ws.receive()`. If the client disconnects, `receive()` returns `None` and the client is removed from the broadcast set.

---

## POST /api/chat (Placeholder)

```json
// Request
{ "message": "Hello", "conversation_id": "abc-123" }

// Response
{ "reply": "Echo from AI companion: Hello", "conversation_id": "abc-123" }
```

---

## POST /api/node/process (Placeholder)

```json
// Request
{ "node_type": "transformNode", "inputs": { "var1": "10" } }

// Response
{ "node_type": "transformNode", "output": { "result": "Processed transformNode with inputs {'var1': '10'}" } }
```

---

## GET /health

```json
{ "status": "ok", "service": "ai-companion" }
```
