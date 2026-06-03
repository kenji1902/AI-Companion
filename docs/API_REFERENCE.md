# API Reference

## Node.js Server (:4000) — Primary API

React UI communicates with the Node.js server directly. All endpoints at `http://localhost:4000`.

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/api/flow/save` | POST | Save flow to JSON file + broadcast via WebSocket |
| `/api/flow/load` | GET | Load saved flow from JSON file |
| `/api/chat` | POST | Chat with AI companion (placeholder) |
| `/api/node/process` | POST | Process a pipeline node (placeholder) |
| `/api/node/execute` | POST | Execute a single node with resolved inputs |
| `/api/node/execute-stream` | POST | Execute with SSE streaming (transform node) |
| `/ws` | WebSocket | Receive flow updates from other users |
| `/ws/terminal` | WebSocket | Interactive terminal session |

## Python Server (:5000) — Optional

Only runs the terminal WebSocket handler. All other logic has been moved to Node.js.

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/ws/terminal` | WebSocket | Interactive terminal session |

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

Side effects: JSON file upsert + WebSocket broadcast to all connected clients.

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

---

### WS /ws/terminal (WebSocket)

Interactive shell terminal. Bidirectional communication. Spawns `cmd.exe` on Windows or `bash` on Unix.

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

### POST /api/node/execute

```json
// Request
{
  "node_id": "transformNode-123",
  "node_type": "transformNode",
  "node_label": "My Transform",
  "inputs": { "var1": "hello", "var2": "world" },
  "config": {
    "inputs": { "var1": { "type": "any", "default": "" } },
    "outputs": { "result": { "type": "any" } },
    "code": "result = var1 + ' ' + var2"
  }
}

// Response
{
  "node_id": "transformNode-123",
  "node_label": "My Transform",
  "node_type": "transformNode",
  "outputs": { "out-result": "hello world" },
  "execution_log": { "code": "...", "stdout": "", "result": { "out-result": "hello world" } },
  "error": null
}
```

---

### POST /api/node/execute-stream

Same request format as `/api/node/execute`, but the response is an SSE (Server-Sent Events) stream:

```
data: {"type":"stdout","line":"Starting..."}

data: {"type":"stdout","line":"Computation done"}

data: {"type":"result","data":{"node_id":"...","outputs":{...}}}
```

---

### GET /health

```json
{ "status": "ok", "service": "node-server" }
```
