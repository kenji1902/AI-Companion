# Architecture

```
Browser (React UI :3000)
       |
       v  (API calls proxied through Node)
Node.js (Express :4000)  <- API gateway
       |
       v  (forwards /api/ai/* routes)
Flask (Python :5000)     <- AI inference & processing
```

## Three Services

| Service | Port | Role | Tech |
|---|---|---|---|
| **React UI** | 3000 | Visual flow editor (ReactFlow) | React, ReactFlow, Monaco Editor |
| **Node.js Server** | 4000 | API gateway, orchestration | Express |
| **Python Flask Server** | 5000 | AI backend, save/load, WebSocket | Flask, flask-sock, SQLite |

## Data Flow for Save/Load

```
React UI (3000)
  │
  ├── services/api.js            HTTP fetch() + WebSocket
  ├── services/serializer.js     ReactFlow state ↔ FlowDocument JSON
  └── App.js                     Triggers saves, handles remote WS updates
       │
       ▼  POST /api/flow/save (flow JSON)
Flask (5000)
  ├── routes.py                  Handles save, load, broadcast
  └── companion.db               SQLite (flows table)
       │
       ▼  Broadcast via WebSocket
Other clients (other browser tabs, other users)
```

## Project Structure

```
├── package.json                  Root - unified scripts
├── docs/                         Documentation
├── node-server/                  Node.js API gateway
│   ├── index.js                  Entry point (Express app setup)
│   ├── package.json
│   ├── .env
│   └── src/
│       ├── routes/
│       │   └── ai.js             AI proxy route handler
│       └── middleware/           (future: auth, validation, etc.)
├── python-server/                Python AI companion
│   ├── requirements.txt
│   ├── .venv/                    Virtual environment (auto-created)
│   ├── run.py                    Entry point
│   ├── .env
│   └── ai_companion/             Flask application package
│       ├── __init__.py           Flask app factory (CORS, WebSocket init)
│       └── routes.py             AI endpoints + save/load/WS
├── react-ui/                     Flow-based node editor
│   ├── package.json
│   ├── public/
│   │   └── index.html
│   └── src/
│       ├── index.js
│       ├── App.js                ReactFlow canvas with drag-drop + save/WS logic
│       ├── components/
│       │   └── Sidebar.js        Node palette & configuration panel
│       ├── nodes/
│       │   ├── index.js          Custom node type registry
│       │   ├── InputNode.js
│       │   ├── LlmNode.js
│       │   ├── OutputNode.js
│       │   └── TransformNode.js  Has variables, code editor, dynamic handles
│       ├── services/
│       │   ├── api.js            HTTP save/load + WebSocket client
│       │   └── serializer.js     ReactFlow state ↔ FlowDocument converter
│       └── styles/
│           ├── App.css           Global layout styles
│           ├── Sidebar.css       Sidebar styles
│           ├── nodeStyles.css    Custom node appearance
│           └── transformNode.css Transform node-specific styles
└── README.md
```
