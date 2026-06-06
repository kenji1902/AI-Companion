# API Reference

## Python FastAPI Server (:5000) — Primary API

The React UI communicates with the Python FastAPI server. All endpoints at `http://localhost:5000`.

### Flow Management

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/flows` | GET | List all saved flows |
| `/flows/{flow_id}` | GET | Load a specific flow |
| `/flows/{flow_id}` | POST | Save a flow |

### Node Execution

| Endpoint | Method | Description |
|---|---|---|
| `/node/execute` | POST | Execute a single node with resolved inputs |
| `/node/execute-stream` | POST | Execute with SSE streaming (for transform nodes) |

### Flow Execution

| Endpoint | Method | Description |
|---|---|---|
| `/flow/run` | POST | Execute a full flow end-to-end with SSE streaming |

### WebSocket

| Endpoint | Protocol | Description |
|---|---|---|
| `/ws/terminal` | WebSocket | Interactive terminal session |

---

### GET /health

```json
{ "status": "ok", "service": "ai-companion-python" }
```

---

### GET /flows

Lists all saved flows.

Response: Array of flow metadata objects.

---

### GET /flows/{flow_id}

Loads a saved flow by ID.

Response 200: Full FlowDocument JSON (nodes + edges + metadata).
Response 404: `{ "error": "Flow '{flow_id}' not found" }`

---

### POST /flows/{flow_id}

Saves a flow.

Request body: FlowDocument JSON (nodes, edges, name, etc.).

Response 200: `{ "status": "ok" }`

---

### POST /node/execute

Execute a single node with resolved inputs.

```json
// Request
{
  "node_id": "transformNode-1710000001",
  "node_type": "transformNode",
  "node_label": "My Transform",
  "inputs": { "var1": "hello", "var2": "world" },
  "config": { ... }
}

// Response
{
  "node_id": "transformNode-1710000001",
  "node_type": "transformNode",
  "node_label": "My Transform",
  "outputs": { "out-result": "hello world" },
  "execution_log": { "code": "...", "stdout": "", "result": {...} },
  "error": null
}
```

---

### POST /node/execute-stream

Same as `/node/execute` but returns an SSE stream.

```
data: {"type":"stdout","line":"Starting..."}

data: {"type":"result","data":{"node_id":"...","outputs":{...}}}
```

---

### POST /flow/run

Execute a full flow from a start node. Returns SSE stream.

```json
// Request
{
  "start_node_id": "output-1",
  "nodes": [...],
  "edges": [...],
  "options": { "plan": [...], "skip_map": {}, "cache": {} }
}
```

SSE events: `order`, `node_start`, `node_result`, `stdout`, `error`, `complete`.

---

### WS /ws/terminal

Interactive shell terminal. Bidirectional WebSocket. Spawns `cmd.exe` on Windows or `bash` on Unix.

## Node.js Server (:4000) — Optional

The Node.js server is a secondary service. It is not required for the core flow editor or executor.

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| ... | ... | Optional endpoints (check node-server/src/routes/) |
