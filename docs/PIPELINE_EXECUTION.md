# Pipeline Execution

Each node has a **▶ play button** in its header. Clicking it runs the pipeline starting from that node — traversing upstream to resolve inputs, executing every reachable node on the backend, and displaying results in a slide-out data visualizer panel.

## Architecture

```
React UI (3000)                                          Flask (5000)
                                                             
  Click ▶ on a node                                          
       │                                                     
       ▼                                                     
  graphResolver.js                                           
    ├── buildGraph(nodes, edges)                             
    ├── topologicalSort(startNodeId)                         
    └── for each node (upstream first):                      
         │                                                   
         ├── resolveInputs() ← from previous results         
         │                                                   
         └── POST /api/node/execute ─────────────► node_executor.py
              { node_id, node_type, inputs, config }    │
                                                   ┌────┴────┐
                                                   │ input   │ → return description
                                                   │ llm     │ → [LLM echo] (placeholder)
                                                   │ transform│ → exec(code) with inputs
                                                   │ output  │ → pass through
                                                   └─────────┘
              ◄─── { outputs, execution_log, error }         │
       │                                                     
       ▼                                                     
  DataVisualizer.js                                          
    └── slide-out panel showing each node's:                 
         - Inputs resolved                                   
         - Outputs produced                                  
         - Code executed                                     
         - Stdout captured (print statements)                
         - Errors (if any)                                   
```

## Graph Traversal Logic

**File:** `react-ui/src/services/graphResolver.js`

### How it works

1. **`runFromNode(startNodeId, nodes, edges)`** — entry point called when play is clicked

2. **`buildGraph(nodes, edges)`** — converts the ReactFlow nodes/edges into an adjacency map:
   ```
   graph = {
     "nodeId1": { node, upstream: [edges], downstream: [edges] },
     "nodeId2": { node, upstream: [edges], downstream: [edges] },
     ...
   }
   ```

3. **`topologicalSort(startNodeId, graph)`** — determines execution order:
   - First walks **upstream** (finding all dependencies of the start node)
   - Then walks **downstream** (finding all nodes that depend on the start node)
   - Returns a flat array like `[inputA, transformB, startNode, outputC]`
   - **Cycle-safe**: tracks visited nodes in a Set

4. **`resolveInputs(nodeId, graph, results)`** — for each node about to execute:
   - Finds all incoming edges
   - Looks up the upstream node's executed result
   - Maps the source handle name (e.g. `"output"`) to the target handle name (e.g. `"var1"`)
   - Strips the `"var-"` prefix for transform node variables

5. **`buildConfig(node)`** — converts ReactFlow node data into the backend config format:
   - Transform node: converts `variables` array → `inputs` object, `outputs` array → `outputs` object
   - Input node: copies `description`

### Example traversal

```
Nodes:
  [Input A] ──output──→ var1 [Transform B] ──out-result──→ [Output C]
  [Input D] ──output──→ var2 ↗

Play clicked on Transform B:

  1. collectUpstream(B) → finds A, D (via upstream edges)
  2. order = [A, D, B]
  3. collectDownstream(B) → finds C
  4. order = [A, D, B, C]

Execution:
  1. Execute A → { outputs: { output: "hello" } }
  2. Execute D → { outputs: { output: "world" } }
  3. Execute B → resolveInputs() finds:
       var1 = A.outputs.output  # "hello"
       var2 = D.outputs.output  # "world"
     POST /api/node/execute with { inputs: { var1: "hello", var2: "world" } }
     → { outputs: { "out-result": "helloworld" } }
  4. Execute C → resolveInputs() finds:
       input = B.outputs["out-result"]  # "helloworld"
     POST /api/node/execute with { inputs: { input: "helloworld" } }
     → { outputs: { output: "helloworld" } }
```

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
    "code": "result = int(var1) + int(var2)\nprint(\"Result:\", result)",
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
    "code": "result = int(var1) + int(var2)\nprint(\"Result:\", result)",
    "stdout": "Result: 52\n",
    "result": { "out-result": 52 }
  },
  "error": null
}
```

### Node Type Execution Logic

| Type | Behavior |
|---|---|
| **inputNode** | Returns `config.description` as `outputs.output` |
| **llmNode** | Takes the first input value as prompt, returns `[LLM echo: ...]` (placeholder) |
| **transformNode** | Runs `exec(code)` with resolved inputs + defaults as local variables. Captures stdout (print statements). Collects named output variables from `exec_locals` |
| **outputNode** | Passes through the first input value as `outputs.output` |

### Transform Node — Stdout Capture

```python
old_stdout = sys.stdout
captured_output = io.StringIO()
sys.stdout = captured_output

try:
    exec(code, exec_globals, exec_locals)
finally:
    sys.stdout = old_stdout

# captured_output.getvalue() → "Result: 52\n"
```

This means any `print()` statements, logging, or other stdout writes in the user's code are captured and returned in `execution_log.stdout`. Displayed in green in the visualizer panel.

### Transform Node — Output Resolution

After `exec()` completes, the executor looks for outputs:

1. Named outputs from `config.outputs` (e.g. `"result"`) → `exec_locals.get("result")`
2. If no outputs defined → falls back to `exec_locals.get("result")`

Output handle names are prefixed with `"out-"` (e.g. `"out-result"`) to match ReactFlow handle IDs.

## Frontend Components

### PlayButton (`react-ui/src/components/PlayButton.js`)

Simple ▶ button rendered in each node header. Props:
- `onPlay` — callback, fires when clicked
- `running` — boolean, shows spinner and disables while executing

### DataVisualizer (`react-ui/src/components/DataVisualizer.js`)

Slide-out panel from the right. Shows one card per executed node:

| Section | Shows when | Content |
|---|---|---|
| Header | always | Step number, node label, node type, error badge |
| Prompt | LLM nodes | The input text sent to the LLM |
| Error | error occurred | Error message in red |
| Outputs | any outputs exist | Key-value pairs of handle name → value |
| Code | transform nodes | The Python code that was executed |
| Stdout | transform nodes with print() | Captured stdout in green monospace |

Click the overlay or × button to dismiss.

## Wiring in App.js

```javascript
const [execResults, setExecResults] = useState(null);
const [runningNodeId, setRunningNodeId] = useState(null);

const handlePlay = useCallback(async (nodeId) => {
  setRunningNodeId(nodeId);
  setExecResults(null);
  try {
    const results = await runFromNode(nodeId, nodesRef.current, edgesRef.current);
    setExecResults(results);
  } catch (err) {
    setExecResults([{ node_id: nodeId, error: err.message }]);
  } finally {
    setRunningNodeId(null);
  }
}, []);
```

Each node receives `onPlay` and `running` via `enrichedNodes`:

```javascript
const enrichedNodes = nodes.map((n) => ({
  ...n,
  data: {
    ...n.data,
    nodeId: n.id,
    onPlay: handlePlay,
    running: runningNodeId === n.id,
  },
}));
```
