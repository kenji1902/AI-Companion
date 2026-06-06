# Architecture

## Data Flow

The React UI talks directly to the Python FastAPI server, which handles all API logic including flow CRUD, node execution, full flow execution with parallel branches, WebSocket sync, and terminal sessions.

```
Browser (React UI :3000)
  │
  ├── services/api.js           HTTP fetch() + WebSocket -> Python :5000
  ├── services/serializer.js    ReactFlow state ↔ FlowDocument JSON
  └── App.js                    Triggers saves, handles remote WS updates
       │
       ▼  POST /api/flow/save
Python FastAPI (:5000)
  ├── routes.py                 All endpoints (flow CRUD, node exec, flow run, terminal)
  ├── graph_resolver.py         Flow execution engine (topological sort, parallel branches, joins)
  ├── flow_store.py             SQLite persistence
  ├── terminal_handler.py       WebSocket terminal
  └── nodes/                    Per-node-type executors
      ├── base.py               BaseNodeExecutor abstract class
      ├── input_node.py         Returns description as output
      ├── llm_node.py           LLM call (placeholder echo)
      ├── transform_node.py     exec(code) with resolved inputs
      ├── output_node.py        Passes through first input
      ├── splitter_node.py      Forks flow into parallel branches
      └── join_node.py          Merges parallel branch results
       │
       ▼  WebSocket broadcast
Other clients (tabs, other users)
```

The Node.js server (:4000) is a separate service used for optional features like file scraping or alternative APIs. It is NOT required for the core flow editor and executor.

## Services

| Service | Port | Role | Tech |
|---|---|---|---|
| React UI | 3000 | Visual flow editor | React, ReactFlow, Monaco Editor |
| Python FastAPI | 5000 | **Primary API** — all endpoints | FastAPI, uvicorn, SQLite |
| Node.js | 4000 | Optional secondary service | Express |

## Project Structure

```
├── package.json                  Root scripts (npm run dev, etc.)
├── README.md
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PIPELINE_EXECUTION.md
│   ├── FLOW_RUNNER.md
│   └── ... (other docs)
│
├── python-server/                ★ Primary API server
│   ├── requirements.txt          FastAPI + uvicorn + aiosqlite
│   ├── run.py                    Entry point (uvicorn)
│   ├── data/                     Runtime data (auto-created)
│   │   └── companion.db          SQLite database
│   └── ai_companion/
│       ├── __init__.py           FastAPI app factory
│       ├── routes.py             All API endpoints + WebSocket
│       ├── graph_resolver.py     Flow execution engine
│       ├── flow_store.py         SQLite persistence
│       ├── terminal_handler.py   Terminal WS handler
│       ├── node_executor.py      Single node execution
│       └── nodes/                Per-node-type executors
│           ├── __init__.py       Executor registry
│           ├── base.py           BaseNodeExecutor abstract class
│           ├── input_node.py     Input node executor
│           ├── llm_node.py       LLM node executor (placeholder)
│           ├── transform_node.py Transform node executor
│           ├── output_node.py    Output node executor
│           ├── splitter_node.py  Splitter node executor
│           └── join_node.py      Join node executor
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
│       │   ├── index.js          Node type registry
│       │   ├── InputNode.jsx
│       │   ├── LlmNode.jsx
│       │   ├── OutputNode.jsx
│       │   └── TransformNode.jsx
│       │   └── features/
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
│       │   ├── graphResolver.js  Frontend-side input resolution
│       │   ├── graphUtils.js     Graph building, topological sort
│       │   └── edgeStyles.js     Edge styling constants
│       └── styles/
│
├── node-server/                   Optional secondary server
│   ├── server.js                  Entry point
│   ├── package.json
│   └── src/
│       ├── routes/
│       │   ├── flow.js           Flow CRUD (file-based)
│       │   └── node.js           Node execution, SSE
│       ├── executors/
│       │   └── index.js          Executor registry
│       ├── terminal.js           Terminal via WebSocket
│       └── wsClients.js          WebSocket management
│
├── test-data/                    Sample flow files for testing
│   ├── simple_transform.json
│   ├── sample_flow.json
│   └── test_flow.json
│
└── run_flow.py                   Standalone flow runner (legacy)
```

## Key Design Decisions

### Why Python for the API?

- **Single language for backend and transform code** — user-provided Python in transform nodes executes natively without subprocess overhead
- **Rich data science ecosystem** — numpy, pandas, scikit-learn available directly in transform node code
- **Simplified deployment** — one language server-side

### Parallel Branch Execution

Splitter nodes fork execution into parallel threads. Each branch runs in its own `threading.Thread`. When branches converge at a join node, a `threading.Event` signals completion — the main thread does not need to poll or traverse branch nodes.

### Input Schema Pre-computation

Instead of iterating edges at runtime to resolve inputs, the engine pre-computes for each node a flat list of `(source_id, source_key, target_key)` tuples. Runtime input resolution is a single loop over pre-computed schemas with no conditional branches.

### SQLite for Storage

Flows are stored in a SQLite database (`python-server/data/companion.db`) using aiosqlite. The schema maps FlowDocument JSON fields to columns for easy querying.
