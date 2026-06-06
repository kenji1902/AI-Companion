# AI Companion

Full-stack application for building AI pipelines with a visual node editor (ReactFlow).

- **React UI** — Drag-and-drop flow editor
- **Python FastAPI Server** — AI backend, persistence (SQLite), real-time sync (WebSocket), flow execution engine
- **Node.js Server** — Optional secondary service (not required)

The React UI talks **directly** to the Python FastAPI server for all API endpoints. The Node.js server is optional and used only for separate features.

---

## Quick Links

| Topic | File |
|---|---|
| Setup, install, env vars, troubleshooting | [docs/SETUP.md](./docs/SETUP.md) |
| Architecture & project structure | [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) |
| FlowDocument schema (nodes, edges, SQLite) | [docs/FLOW_SCHEMA.md](./docs/FLOW_SCHEMA.md) |
| Save & load logic (triggers, debounce, serializer) | [docs/SAVE_LOAD.md](./docs/SAVE_LOAD.md) |
| WebSocket real-time sync & conflict prevention | [docs/WEBSOCKET_SYNC.md](./docs/WEBSOCKET_SYNC.md) |
| Node types & how to add a new one | [docs/NODE_TYPES.md](./docs/NODE_TYPES.md) |
| Pipeline execution (graph resolver, play button, visualizer) | [docs/PIPELINE_EXECUTION.md](./docs/PIPELINE_EXECUTION.md) |
| Full API reference | [docs/API_REFERENCE.md](./docs/API_REFERENCE.md) |

---

## Quick Start

```bash
# Install everything
npm run install:all

# Run all 3 services
npm run dev
```

- React UI: http://localhost:3000
- Python API: http://localhost:5000
- Node (optional): http://localhost:4000

---

## Tech Stack

| Layer | Tech | Purpose |
|---|---|---|
| Frontend | React, ReactFlow, Monaco Editor | Visual flow editor |
| Backend | Python, FastAPI, uvicorn, aiosqlite | AI logic, save/load, WebSocket, flow execution |
| Optional | Node.js, Express | Route proxy, orchestration |
| Persistence | SQLite (`companion.db`) | Flow document storage |
