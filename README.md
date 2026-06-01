# AI Companion

Full-stack application for building AI pipelines with a visual node editor (ReactFlow).

- **React UI** — Drag-and-drop flow editor
- **Node.js Server** — API gateway / orchestration
- **Python Flask Server** — AI backend, persistence (SQLite), real-time sync (WebSocket)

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
- Node.js: http://localhost:4000
- Flask: http://localhost:5000

---

## Tech Stack

| Layer | Tech | Purpose |
|---|---|---|
| Frontend | React, ReactFlow, Monaco Editor | Visual flow editor |
| API Gateway | Node.js, Express | Route proxy, orchestration |
| Backend | Python, Flask, flask-sock | AI logic, save/load, WebSocket |
| Persistence | SQLite (`companion.db`) | Flow document storage |
