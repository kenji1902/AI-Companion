# Architecture

## Data Flow (Current)

The React UI talks **directly** to Flask. The Node.js server is not in the critical path.

```
Browser (React UI :3000)
  │
  ├── services/api.js           HTTP fetch() + WebSocket
  ├── services/serializer.js    ReactFlow state ↔ FlowDocument JSON
  └── App.js                    Triggers saves, handles remote WS updates
       │
       ▼  POST /api/flow/save
Flask (Python :5000)
  ├── routes.py                 Handles save, load, broadcast
  └── companion.db              SQLite (flows table)
       │
       ▼  WebSocket broadcast
Other clients (tabs, other users)
```

## Services

| Service | Port | Role | Tech |
|---|---|---|---|
| React UI | 3000 | Visual flow editor | React, ReactFlow, Monaco Editor |
| Flask | 5000 | AI backend, persistence, real-time sync | Flask, flask-sock, SQLite |
| Node.js | 4000 | Optional auth / middleware (idle) | Express |

## Node.js Server — When to Use It

The Node server is **optional**. It's only useful when:

- **Auth** — JWT tokens, session management, API key validation before requests hit your backend
- **Rate limiting** — Throttle API calls per user
- **Multi-backend routing** — You expand beyond one Python server to multiple microservices
- **WebSocket at scale** — flask-sock handles dozens of concurrent connections fine; Node handles thousands

To put Node in the path, change `API_BASE` in `react-ui/src/services/api.js` from `http://localhost:5000` to `http://localhost:4000` and add auth middleware to the proxy.

## Project Structure

```
├── package.json                  Root scripts
├── docs/                         Documentation
├── node-server/                  Node.js (optional auth gateway)
│   ├── index.js
│   ├── package.json
│   └── src/
│       ├── routes/ai.js          AI proxy handler
│       └── middleware/           (future: auth, validation)
├── python-server/                Python AI companion
│   ├── requirements.txt
│   ├── .venv/                    Virtual env (auto-created)
│   ├── run.py                    Entry point
│   ├── .env
│   └── ai_companion/
│       ├── __init__.py           Flask app factory
│       └── routes.py             All endpoints
├── react-ui/                     Flow editor
│   ├── package.json
│   ├── public/index.html
│   └── src/
│       ├── index.js
│       ├── App.js                Canvas + save/WS logic
│       ├── components/
│       │   └── Sidebar.js        Palette & config panel
│       ├── nodes/
│       │   ├── index.js          Node type registry
│       │   ├── InputNode.js
│       │   ├── LlmNode.js
│       │   ├── OutputNode.js
│       │   └── TransformNode.js  Variables, code editor, dynamic handles
│       ├── services/
│       │   ├── api.js            HTTP save/load + WebSocket client
│       │   └── serializer.js     ReactFlow state ↔ FlowDocument
│       └── styles/
│           ├── App.css
│           ├── Sidebar.css
│           ├── nodeStyles.css
│           └── transformNode.css
└── README.md
```
