# Pipeline Execution

Each node has a **▶ play button** in its header. Clicking it runs the pipeline starting from that node — traversing upstream to resolve inputs, executing every reachable node on the Python backend, and displaying results in a slide-out data visualizer panel.

## Architecture

```
React UI (3000)                                          Python FastAPI (5000)
                                                             
  Click ▶ on a node                                          
       │                                                     
       ▼                                                     
  Frontend graphResolver.js (native JS)                      
    ├── buildGraph(nodes, edges)                             
    ├── topologicalSort(startNodeId)                         
    └── for each node (upstream first):                      
         │                                                   
         ├── resolveInputs() ← from previous results         
         │                                                   
         └── POST /api/node/execute ─────────────► route
              { node_id, node_type, inputs, config }    │
                                                   ┌────┴────┐
                                                   │ input   │ → return description
                                                   │ llm     │ → echo (placeholder)
                                                   │ transform│ → exec(code) with inputs
                                                   │ output  │ → pass through
                                                   └─────────┘
              ◄─── { outputs, execution_log, error }         │
       │                                                     
       ▼                                                     
  DataVisualizer.js                                          
    └── slide-out panel showing each node's results
```

Or, for full-flow execution with parallel branches (via POST /api/flow/run):

```
React UI                                          Python FastAPI (:5000)
  POST /api/flow/run ──────────────────────────► routes.py
  { start_node_id, nodes, edges }                     │
                                                      ▼
                                               graph_resolver.py
                                                 ├── build_node_map()      — O(1) lookups
                                                 ├── wire_edges()          — fast edge wiring
                                                 ├── build_input_schemas() — pre-computed wiring
                                                 ├── build_branch_tree()   — splitter/join topology
                                                 └── build_execution_plan() — flat plan
                                                      │
                                                      ▼
                                               Flat plan of steps:
                                                 [{type:"node", id:"input-1"},
                                                  {type:"node", id:"splitter-1"},
                                                  {type:"parallel_branches", ...},
                                                  {type:"node", id:"join-1"},
                                                  ...]
                                                      │
                                                      ▼
                                               Execute plan:
                                                 ├── node steps: resolve_inputs_fast() + execute_node()
                                                 └── parallel_branches: threading.Event coordination
                                                      │
              ◄─── SSE event stream                    │
              {type:"node_result", data:{...}}          │
              {type:"complete"}                         │
```

## Graph Resolver Engine

**File:** `python-server/ai_companion/graph_resolver.py`

The execution engine is designed for speed. It builds all graph structures once, then produces a flat execution plan with no runtime traversal.

### Key Functions

| Function | Purpose |
|---|---|
| `build_node_map(nodes)` | O(1) lookup map from node IDs to {node, edges} |
| `wire_edges(node_map, edges)` | Populates upstream/downstream edge lists |
| `build_input_schemas(node_map)` | Pre-computes input resolution for every node |
| `build_branch_tree(node_map)` | Identifies splitters, branches, joins |
| `build_execution_plan(...)` | Produces flat step list + hash for caching |
| `resolve_inputs_fast(node_id, schemas, results)` | Flat loop over pre-computed tuples |
| `run_flow(start_node_id, nodes, edges, options)` | Main entry point |

### The Flat Optimization Model

The data structures are deliberately **flat**, not tree-based:

- **`node_map`** — dict: `node_id → {node, upstream_edges[], downstream_edges[]}`
- **`input_schemas`** — dict: `node_id → [(source_id, source_key, target_key, is_fallback), ...]`
- **`branch_tree`** — structured only for splitters that fork: `splitter_id → {branches: [{handle, nodes[], join_node_id}]}`
- **`plan`** — flat list: `[{type:"node"}, {type:"parallel_branches"}, ...]`

No tree traversal, no recursive walks at runtime. Everything is pre-computed.

### Optimizations

| Optimization | What it eliminates |
|---|---|
| **Pre-computed input schemas** | Runtime edge iteration and key fallback logic in `resolve_inputs` |
| **Execution plan caching** | Repeated `topological_sort()` calls for the same flow |
| **threading.Event at join points** | Polling results dict or thread.join() overhead |
| **Flat plan execution** | No graph traversal in the main loop — just iterate steps |

### SSE Event Stream

The `/api/flow/run` endpoint returns a Server-Sent Events stream:

| Event | When | Data |
|---|---|---|
| `order` | Before execution | Array of node IDs |
| `node_start` | Before each node | `{ node_id }` |
| `node_result` | After each node | Full result object |
| `stdout` | Transform node prints | `{ node_id, line }` |
| `error` | Unhandled error | `{ error }` |
| `complete` | All nodes done | `{}` |

## Backend Node Executor

**File:** `python-server/ai_companion/node_executor.py`

### Endpoint

```
POST /api/node/execute
```

### Request

```json
{
  "node_id": "transformNode-1710000001",
  "node_type": "transformNode",
  "node_label": "My Transform",
  "inputs": { "var1": "hello", "var2": "42" },
  "config": {
    "code": "result = int(var1) + int(var2)",
    "inputs": { "var1": { "type": "any", "default": "" }, "var2": { "type": "any", "default": "42" } },
    "outputs": { "result": { "type": "any" } }
  }
}
```

### Response

```json
{
  "node_id": "transformNode-1710000001",
  "node_type": "transformNode",
  "outputs": { "out-result": 52 },
  "execution_log": {
    "code": "result = int(var1) + int(var2)",
    "stdout": "",
    "result": { "out-result": 52 }
  },
  "error": null
}
```

### Node Type Execution

| Type | Behavior |
|---|---|
| **inputNode** | Returns `config.description` as `outputs.output` |
| **llmNode** | Takes the first input value as prompt, returns `[LLM echo: ...]` (placeholder) |
| **transformNode** | Runs `exec(code)` with resolved inputs + defaults. Captures stdout. Named outputs get `"out-"` prefix |
| **outputNode** | Passes through the first input value as `outputs.output` |
| **splitterNode** | Forks flow — each output passes through the corresponding input value |
| **joinNode** | Merges branch results — receives all upstream outputs as a combined dict |

## Frontend Components

### PlayButton

Simple ▶ button rendered in each node header. Shows spinner while running.

### DataVisualizer

Slide-out panel from the right. Shows one card per executed node with sections for outputs, code, stdout, and errors.
