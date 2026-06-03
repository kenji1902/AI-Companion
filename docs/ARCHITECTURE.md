# Architecture

## Data Flow

The React UI talks **directly** to the Node.js server, which handles all API logic.
The Python server is optional — it's only used for running user-provided transform
code (as a subprocess spawned by Node.js) and as a standalone terminal server.

```
Browser (React UI :3000)
  │
  ├── services/api.js           HTTP fetch() + WebSocket -> Node.js :4000
  ├── services/serializer.js    ReactFlow state ↔ FlowDocument JSON
  └── App.js                    Triggers saves, handles remote WS updates
       │
       ▼  POST /api/flow/save
Node.js (:4000)
  ├── routes/flow.js            Save/load flow documents (JSON file)
  ├── routes/node.js            Node execution and SSE streaming
  ├── executors/                Per-node-type executor plugins
  │   ├── inputNode.js          Returns description as output value
  │   ├── llmNode.js            LLM call (placeholder echo)
  │   ├── outputNode.js         Passes first input through as output
  │   └── transformNode.js      Spawns Python subprocess for code execution
  ├── flowStore.js              JSON file persistence (node-server/data/flows.json)
  ├── wsClients.js              WebSocket broadcast for flow sync
  └── terminal.js               Built-in terminal WebSocket (spawns shell)
       │
       ▼  subprocess
Python (for transform code only)
  └── python_runner/run_transform.py   Executes user Python code with resolved inputs
       │
       ▼  WebSocket broadcast (/ws)
Other clients (tabs, other users)
```

## Services

| Service | Port | Role | Tech |
|---|---|---|---|
| React UI | 3000 | Visual flow editor | React, ReactFlow, Monaco Editor |
| Node.js | 4000 | **Primary API** — all endpoints | Express, ws |
| Python | 5000 | Terminal only (optional) | FastAPI, uvicorn |

## Project Structure

```
├── package.json                  Root scripts (npm run dev, etc.)
├── .gitignore
├── README.md
├── docs/
│   ├── API_REFERENCE.md
│   ├── ARCHITECTURE.md
│   ├── SETUP.md
│   └── ... (other docs)
│
├── node-server/                  ★ Primary API server
│   ├── index.js                  Entry point — HTTP + WebSocket
│   ├── package.json
│   ├── python_runner/            Python subprocess scripts
│   │   └── run_code.py          Executes user code from transform nodes
│   ├── data/                     Runtime data (auto-created)
│   └── src/
│       ├── flowStore.js          JSON file persistence
│       ├── terminal.js           Shell terminal via WebSocket
│       ├── wsClients.js          WebSocket client management
│       ├── routes/
│       │   ├── flow.js           Save/load flow documents
│       │   └── node.js           Execute nodes, SSE streaming, chat
│       ├── executors/
│       │   ├── index.js          Executor registry
│       │   ├── inputNode.js
│       │   ├── llmNode.js
│       │   ├── outputNode.js
│       │   └── transformNode.js  (calls Python subprocess)
│       └── middleware/           (future: auth, validation)
│
├── python-server/                Optional Python server
│   ├── requirements.txt          FastAPI + uvicorn
│   ├── .venv/                    Virtual environment
│   ├── run.py                    Entry point (uvicorn)
│   └── ai_companion/
│       ├── __init__.py           FastAPI app factory
│       ├── routes.py             Only terminal WebSocket
│       ├── terminal_handler.py   Terminal WS handler
│       ├── node_executor.py      (legacy, not used by frontend)
│       └── nodes/                (legacy, kept for reference)
│
├── react-ui/                     Flow editor frontend
│   ├── package.json
│   ├── public/index.html
│   └── src/
│       ├── index.js
│       ├── App.js                Canvas + save/WS logic
│       ├── components/
│       │   ├── Sidebar.js        Node palette & config panel
│       │   ├── PlayButton.jsx    Run pipeline button
│       │   ├── DataVisualizer.jsx Result display panel
│       │   ├── ModalEditor.jsx   Generic modal for editing
│       │   ├── TerminalPanel.jsx xterm.js terminal UI
│       │   └── TerminalToggle.jsx Terminal toggle button
│       ├── nodes/
│       │   ├── index.js          Node type registry + executors
│       │   ├── InputNode.jsx
│       │   ├── LlmNode.jsx
│       │   ├── OutputNode.jsx
│       │   └── TransformNode.jsx
│       │   └── features/         Shared node features
│       │       ├── Header/
│       │       ├── Description/
│       │       ├── CodeEditor/
│       │       ├── VariableInputs/
│       │       └── DynamicOutputs/
│       ├── hooks/
│       │   ├── useFlowExecution.js   Run pipeline logic
│       │   ├── useFlowPersistence.js Auto-save/load
│       │   ├── useTerminal.js        Terminal integration
│       │   └── useDebounce.js
│       ├── services/
│       │   ├── api.js            HTTP + WebSocket client
│       │   ├── serializer.js     ReactFlow state ↔ FlowDocument
│       │   ├── graphResolver.js  Resolve inputs + execute upstream
│       │   ├── graphUtils.js     Graph building, topological sort
│       │   └── edgeStyles.js     Edge styling constants
│       └── styles/
│           ├── App.css
│           ├── Sidebar.css
│           ├── nodeStyles.css
│           ├── transformNode.css
│           ├── dataVisualizer.css
│           ├── modalEditor.css
│           └── terminal.css
│
├── test-data/                    Sample flow files for testing
│   ├── sample_flow.json
│   ├── simple_transform.json
│   ├── test_flow.json
│   └── test_input.json
│
└── run_flow.py                   Standalone flow runner (legacy)
```

## Key Design Decisions

### Why Node.js instead of Python for the API?

- **Single language for frontend and server** — both are JavaScript/Node.js
- **Event-driven by nature** — WebSockets, subprocess I/O, SSE streaming all use the same async model
- **Simpler deployment** — one runtime instead of two, no worrying about Python venv/version
- **xterm.js terminal** — the frontend already uses a web terminal; having Node.js handle it directly removes the Python bridge

### Python is still used for transform nodes

User-provided Python code in transform nodes is executed by spawning a Python subprocess. This keeps the full Python runtime available for data science code while the Node.js server handles orchestration.

### SQLite for storage

Flows are stored in a SQLite database (`node-server/data/companion.db`) using Node.js's built-in `node:sqlite` (available since Node 22). This provides reliable concurrent access without external dependencies. The schema matches the original Python server's SQLite table for easy migration.
