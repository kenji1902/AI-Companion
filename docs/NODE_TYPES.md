# Node Types

## Current Nodes

All nodes are **placeholder / demo UI components**. They render on the canvas, can be connected visually, but do not execute any backend logic yet.

| Node | Handles | Purpose |
|---|---|---|
| **Input** | 1 source (right) | Entry point for user data (text, prompt, file) |
| **LLM** | 1 target (left), 1 source (right) | Sends input to a language model and returns a response |
| **Transform** | 1 target (left), 1 source (right) | Processes or transforms data with configurable variables |
| **Output** | 1 target (left) | Terminal node - displays or exports results |

Handle layout for linear pipelines:

```
[Input] --> [LLM] --> [Transform] --> [Output]
```

## Adding a New Node Type

### 1. Create the component

```javascript
// react-ui/src/nodes/MyNode.js
import React from "react";
import { Handle, Position } from "reactflow";

export default function MyNode({ data, selected }) {
  return (
    <div className={`custom-node my-node${selected ? " selected" : ""}`}>
      <Handle type="target" position={Position.Left} id="input" />
      <div className="custom-node-header">
        <span className="node-icon my-node-icon">M</span>
        <span>{data.label}</span>
      </div>
      <Handle type="source" position={Position.Right} id="output" />
    </div>
  );
}
```

### 2. Register it

```javascript
// react-ui/src/nodes/index.js
import MyNode from "./MyNode";

export const nodeTypes = {
  inputNode: InputNode,
  llmNode: LlmNode,
  outputNode: OutputNode,
  transformNode: TransformNode,
  myNode: MyNode,   // ← add here
};
```

### 3. Add to sidebar

```javascript
// react-ui/src/components/Sidebar.js
const nodeTypesList = [
  { type: "inputNode", label: "Input", ... },
  { type: "llmNode", label: "LLM", ... },
  { type: "transformNode", label: "Transform", ... },
  { type: "outputNode", label: "Output", ... },
  { type: "myNode", label: "My Node", icon: "M", ... },  // ← add here
];
```

## Transform Node (Special)

The TransformNode is more complex than the others. It has:

- **Dynamic input handles** — each variable creates an input handle labeled `var-{name}`
- **Dynamic output handles** — each output creates an output handle
- **Monaco code editor** — accessible via a button that opens a full-screen modal
- **Variable management** — users can add/remove variables with names and default values

### Transform Node State Shape

```javascript
data = {
  label: "Transform",
  description: "...",
  variables: [
    { name: "var1", value: "" },
    { name: "var2", value: "42" },
  ],
  outputs: [
    { name: "result" },
  ],
  code: "result = int(var1) + int(var2)",
  onUpdate: fn,      // injected by App.js
  openModal: fn,     // injected by App.js
}
```

### Serialization

When saving, `serializeNodeConfig()` converts:
```javascript
// variables array → inputs object
config.inputs = {
  "var1": { type: "any", default: "" },
  "var2": { type: "any", default: "42" }
}

// outputs array → outputs object
config.outputs = {
  "result": { type: "any" }
}
```

When loading, `deserializeNodeConfig()` reverses the conversion.
