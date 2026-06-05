# New Node Types — Design Doc

## Overview
Six new node types across three feature areas:
1. **Reusability**: Module Node + Function Node
2. **Parallelism**: Splitter Node + Join Node
3. **Looping**: Loop Start + Loop End

---

## 1. Module Node

| Field | Value |
|-------|-------|
| **Type** | `moduleNode` |
| **Handles** | None (no inputs, no outputs) |
| **Purpose** | Shared global code — imports, constants, utility functions |
| **When it runs** | Once per flow execution, before all other nodes |
| **How it's accessed** | Injects everything into Python's `exec_globals`. Other nodes just use the names directly. |
| **UI Elements** | • Code editor<br>• Name/label field<br>• Enable/disable toggle |
| **Edge cases** | • Multiple Module Nodes — execute in order, later ones can use earlier ones<br>• Disabled module = nothing injected<br>• Name collisions — later module overwrites earlier |

```
┌──────────────────────┐
│  📦 Module Node      │
│  "math_utils"        │
│  ┌────────────────┐  │
│  │ import math    │  │
│  │ PI = 3.14159   │  │
│  │ def clamp(v):  │  │
│  │   return max(  │  │
│  │     min(v,1),0)│  │
│  └────────────────┘  │
└──────────────────────┘

Usage in any other node's code:
    result = clamp(value)  # just works, no wiring needed
```

### Frontend Files
- `react-ui/src/nodes/ModuleNode.jsx` — React component
- `react-ui/src/nodes/ModuleNode.css` — styles (or reuse existing styles)

### Backend Files
- `python-server/ai_companion/nodes/module_node.py` — Python executor
- `node-server/src/executors/moduleNode.js` — Node.js executor

### Registration
- `react-ui/src/nodes/index.js` — add `moduleNode` to `nodeTypes` and `executors`
- `python-server/ai_companion/nodes/__init__.py` — register `moduleNode`
- `node-server/src/executors/index.js` — register `moduleNode`

### Graph Resolver Changes
- Before normal execution, find all Module Nodes, sort them topologically (by edges between modules), execute them, collect their namespace, pass as `global_namespace` to all subsequent node executions.

---

## 2. Function Node

| Field | Value |
|-------|-------|
| **Type** | `functionNode` |
| **Handles** | Dynamic inputs (parameters), dynamic outputs (return values) |
| **Purpose** | Reusable parameterized code block |
| **When it runs** | Only when called — waits for input values from wired connections |
| **How it's used** | Wire its output to another node's variable input. The function's return value becomes available as a variable in the target node's code. |
| **UI Elements** | • Code editor<br>• Name/label field<br>• Variable inputs (like Transform Node)<br>• Dynamic outputs (like Transform Node) |
| **Edge cases** | • Function calls another function (nesting)<br>• Recursive call (need max depth guard)<br>• No inputs wired — use defaults from variable config |

```
┌──────────────────────┐
│  🔧 Function Node    │
│  "process_data"      │
│                      │
│  [var: data] ────▶  │
│  [var: factor] ──▶  │  ┌────────────────┐
│                      │  │ result =       │
│                      │  │  data * factor │
│                      │  └────────────────┘
│                      │
│     ───▶ [out: result]
└──────────────────────┘

Transform Node with "calc" variable input wired to Function Node's "result":
    output = calc(input_data, 2)
```

### Frontend Files
- `react-ui/src/nodes/FunctionNode.jsx` — React component (similar to TransformNode)

### Backend Files
- `python-server/ai_companion/nodes/function_node.py` — Python executor
- `node-server/src/executors/functionNode.js` — Node.js executor

### Registration
- Same pattern as other nodes in `index.js` and `__init__.py`

### Graph Resolver Changes
- Function Node is **called by other nodes**, not walked like a regular node. The resolver needs to special-case it — when a node's executor encounters a variable that's wired to a Function Node, it should execute that function node first and substitute the result.

---

## 3. Splitter Node

| Field | Value |
|-------|-------|
| **Type** | `splitterNode` |
| **Handles** | 1 input, multiple dynamic outputs |
| **Purpose** | Fan-out — sends the same input to multiple parallel branches |
| **When it runs** | When flow reaches it (after upstream node completes) |
| **Behavior** | Passes the **exact same input data** to every connected output handle. Each branch executes in parallel. |
| **UI Elements** | • Dynamic output handles (add/remove like Transform's variables)<br>• No code editor (just passes data through) |
| **Edge cases** | • No branches connected — acts as passthrough<br>• Dynamic output naming — each handle has a name for identification |

```
[Node1] ──► [Splitter]
                │
          ┌─────┼─────┐
          │     │     │
       [T1]   [T2]   [T3]
       
T1, T2, T3 all receive the same input simultaneously.
```

### Frontend Files
- `react-ui/src/nodes/SplitterNode.jsx`

### Backend Files
- `python-server/ai_companion/nodes/splitter_node.py` — simple passthrough
- `node-server/src/executors/splitterNode.js` — simple passthrough

### Graph Resolver Changes
- **Major change needed**: When resolver encounters a Splitter Node, it needs to:
  1. Identify all downstream branches (paths from each output handle)
  2. Execute each branch concurrently (using `Promise.all` or similar)
  3. All branches receive the same input data
  4. Store results keyed by branch identifier

---

## 4. Join Node

| Field | Value |
|-------|-------|
| **Type** | `joinNode` |
| **Handles** | Multiple dynamic inputs, 1 output |
| **Purpose** | Sync point — waits for ALL upstream parallel branches to complete, then merges results |
| **When it runs** | After ALL upstream branches finish |
| **Behavior** | Blocks until every connected upstream branch has a result. All results are available in code by branch/handle name. |
| **UI Elements** | • Dynamic input handles (add/remove)<br>• Code editor (to define merge logic)<br>• Each input maps to a branch from Splitter |
| **Edge cases** | • Some branches error out — configurable: fail join or skip errors<br>• No branches connected — acts as passthrough<br>• Join without Splitter — just waits for multiple upstream nodes |

```
          ┌──► [LLM] ──┐
[Input] ──┤            ├──► [Join Node] ──► [Final]
          └──► [T2]  ──┘

Join Node code (branch outputs available as variables):
    combined = {
        "llm_response": llm_output,
        "processed_data": t2_output
    }
    result = combined
```

### Frontend Files
- `react-ui/src/nodes/JoinNode.jsx` — similar to TransformNode (code editor + variable inputs)

### Backend Files
- `python-server/ai_companion/nodes/join_node.py` — takes all inputs, runs code to merge
- `node-server/src/executors/joinNode.js`

### Graph Resolver Changes
- **Major change needed**: Join Node needs to:
  1. Identify all upstream branches it depends on
  2. Wait for all of them to resolve (collect their outputs)
  3. Pass all collected outputs as its inputs
  4. Execute its merge code

---

## Tool-Enhanced LLM Node (Planned)

Turn the current simple LLM node into a proper agent node with configurable tool capabilities.

### Design

```
LLM Node
┌──────────────────────────────────────────┐
│ [Bot] My LLM                          ▶  │
│──────────────────────────────────────────│
│ Model: [Ollama/Mistral/... ▼]            │
│──────────────────────────────────────────│
│ Context                                + │
│  ● system_prompt ─────────────────── ●  │  ← output handle
│──────────────────────────────────────────│
│ Tools                                  + │
│  ● web_search     [click to edit]        │  ← opens prompt modal
│  ● calculator     [click to edit]        │
│  ● custom_tool_1  [click to edit]        │
└──────────────────────────────────────────┘
```

### How it works

Each tool is a **prompt fragment** injected into the LLM's system message:

1. **Context input** — variable input handle for system prompt / context
2. **Tool rows** — each row has:
   - A **name** (label)
   - A **clickable prompt** that opens a modal editor
3. At execution, the backend:
   - Combines: system prompt + all tool prompts → final system message
   - Sends to the selected LLM provider
   - Parses the response for tool markers like `[TOOL_NAME: args]`
   - Executes matched tools and feeds results back
   - Returns final LLM response

### Tool prompt examples

**Calculator tool prompt:**
```
When you need to perform arithmetic or mathematical calculations, 
respond with: [CALCULATOR: <expression>]
The system will evaluate it and return the result.
```

**Web search tool prompt:**
```
When you need current information or facts you're unsure about, 
respond with: [WEB_SEARCH: <query>]
The system will search the web and return results.
```

### Implementation plan

- **Frontend**: New LLM node UI with model dropdown + tool list rows + clickable prompt modal (reuses `ModalEditor`)
- **Backend executor**: Handles model selection, prompt assembly, tool marker parsing, and tool execution
- **Backend tools**: Each tool is a module with `{ name, description, execute(input) → result }`
- **API keys**: Stored in config for different providers

---

## 5. Loop Start + Loop End

### Loop Start

| Field | Value |
|-------|-------|
| **Type** | `loopStartNode` |
| **Handles** | 1 input (entry), 1 output (to loop body) |
| **Purpose** | Marks the beginning of a loop body |
| **UI Elements** | • Label field<br>• No code editor (just marker) |

### Loop End

| Field | Value |
|-------|-------|
| **Type** | `loopEndNode` |
| **Handles** | 1 input (from loop body), 1 output (exit — goes downstream after loop ends) |
| **Purpose** | Marks the end of a loop body. Checks condition: continue looping or exit. |
| **Behavior** | • Has a code editor where user writes the loop condition<br>• Special variable `loop_continue` — if True, jumps back to Loop Start<br>• Special variable `result` — if set, exits loop and sends downstream<br>• Has `iterations` counter automatically available in code |
| **UI Elements** | • Code editor<br>• "Connect to Loop Start" button → opens a modal/badge showing available Loop Start nodes to target<br>• Max iterations safety setting |
| **Visual Connector** | • Adjustable bezier curve from Loop End back to Loop Start<br>• Draggable control points (like Photoshop pen tool)<br>• Different visual style (dashed line, distinct color)<br>• Can be hidden/toggled if cluttering |

```
[Loop Start] ──► [Transform A] ──► [Transform B] ──► [Loop End]
       ▲                                                   │
       │                ╭────────────────────╮             │
       ╰────────────────┤  adjustable loop   ├─────────────╯
                        │  visual connector   │
                        ╰────────────────────╯

Loop End code:
    iterations = iterations + 1
    if iterations < 10:
        loop_continue = True   # goes back to Loop Start
    else:
        result = accumulated_data   # exits the loop
```

### Frontend Files
- `react-ui/src/nodes/LoopStartNode.jsx`
- `react-ui/src/nodes/LoopEndNode.jsx`
- Custom edge component for adjustable bezier connector

### Backend Files
- `python-server/ai_companion/nodes/loop_start_node.py`
- `python-server/ai_companion/nodes/loop_end_node.py`
- `node-server/src/executors/loopStartNode.js`
- `node-server/src/executors/loopEndNode.js`

### Graph Resolver Changes
- **Major change needed**: Loop requires:
  1. When resolver reaches Loop End and condition is true, it needs to **re-execute** the body nodes (Loop Start → ... → Loop End)
  2. Track iteration count to prevent infinite loops
  3. Each iteration's outputs feed into the next iteration's inputs
  4. When condition is false, pass result downstream of Loop End
  5. This breaks the simple topological sort model

---

## Implementation Order (Suggested)

1. **Module Node** — simplest, no handles, just injects globals
2. **Function Node** — builds on Module's code execution pattern
3. **Splitter + Join** — need to be done together, requires graph resolver changes
4. **Loop Start + End** — most complex, requires loop-aware resolver

## Existing Patterns to Follow

### React Component Structure (from TransformNode.jsx)
- `HeaderSection` with icon + label
- `DescriptionSection`
- `VariableInputHandles` + `useVariableInputs` (for nodes with variable inputs)
- `DynamicOutputHandles` + `useDynamicOutputs` (for nodes with dynamic outputs)
- `CodeEditorPreview` + `useCodeEditor` (for nodes with code)
- Executor plugin with `buildConfig()` and `execute()`

### Backend Pattern (from transform_node.py)
- Extend `BaseNodeExecutor`
- Set `node_type` class variable
- Implement `execute()` returning `{ outputs, log, error }`
- Optionally implement `execute_stream()` for streaming

### Registration Pattern
- Frontend: Add to `react-ui/src/nodes/index.js` (both `nodeTypes` and `executors`)
- Python: Add to `python-server/ai_companion/nodes/__init__.py`
- Node.js: Add to `node-server/src/executors/index.js`
