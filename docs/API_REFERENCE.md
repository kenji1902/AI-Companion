# API Reference

## Flask Server (:5000) — Primary API

React UI communicates with Flask directly. All endpoints at `http://localhost:5000`.

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/api/flow/save` | POST | Save flow to SQLite + broadcast via WebSocket |
| `/api/flow/load` | GET | Load saved flow from SQLite |
| `/api/chat` | POST | Chat with AI companion (placeholder) |
| `/api/node/process` | POST | Process a pipeline node (placeholder) |
| `/api/node/execute` | POST | Execute a single node with resolved inputs (see PIPELINE_EXECUTION.md) |
| `/ws` | WebSocket | Receive flow updates from other users |

## Node.js Server (:4000) — Optional

Not in the critical path. Currently unused by React UI.

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/api/ai/:endpoint` | POST | Proxies to Flask (reserved for future auth) |

To activate: change `API_BASE` in `react-ui/src/services/api.js` to `http://localhost:4000`.

---

### POST /api/flow/save

Request: FlowDocument JSON

```json
{
  "id": "flow-main",
  "name": "Main Flow",
  "version": "1.0",
  "nodes": [],
  "edges": []
}
```

Response 200:
```json
{ "status": "ok" }
```

Response 400:
```json
{ "error": "No flow data provided" }
```

Side effects: SQLite upsert + WebSocket broadcast to all connected clients.

---

### GET /api/flow/load

Response 200: Full FlowDocument JSON.  
Response 404:
```json
{ "error": "No flow found" }
```

---

### WS /ws (WebSocket)

Server sends full FlowDocument JSON to all clients whenever a save occurs.

Direction: Server → Client only.

Message format:
```json
{
  "id": "flow-main",
  "name": "Main Flow",
  "version": "1.0",
  "nodes": [ ... ],
  "edges": [ ... ]
}
```

Keep-alive: Server blocks on `ws.receive()`. Client disconnect returns `None`, client removed from broadcast set.

---

### POST /api/chat (Placeholder)

```json
// Request
{ "message": "Hello", "conversation_id": "abc-123" }

// Response
{ "reply": "Echo from AI companion: Hello", "conversation_id": "abc-123" }
```

---

### POST /api/node/process (Placeholder)

```json
// Request
{ "node_type": "transformNode", "inputs": { "var1": "10" } }

// Response
{ "node_type": "transformNode", "output": { "result": "Processed transformNode with inputs {'var1': '10'}" } }
```

---

### GET /health

```json
{ "status": "ok", "service": "ai-companion" }
```
