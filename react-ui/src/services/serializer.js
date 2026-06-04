/**
 * Convert ReactFlow nodes + edges → FlowDocument JSON
 * This is the canonical schema shared with the Python backend.
 *
 * FlowDocument {
 *   id: string
 *   name: string
 *   version: string
 *   nodes: FlowNode[]
 *   edges: FlowEdge[]
 * }
 *
 * FlowNode {
 *   id: string
 *   type: string
 *   label: string
 *   description: string
 *   position: { x, y }
 *   config: { inputs?, outputs?, code?, ... }
 * }
 *
 * FlowEdge = ReactFlow edge (source, target, sourceHandle, targetHandle, id)
 */

const FLOW_VERSION = "1.0";

function serializeNodeConfig(node) {
  const {
    label, description, variables, outputs, code,
    onUpdate, openModal,
    nodeId, running, executing, isExecuting, skip,
    onPlay, hasReactiveUpstream, onToggleSkip, getCachedResult,
    ...rest
  } = node.data || {};

  const config = { ...rest };

  // Transform node-specific config
  if (node.type === "transformNode") {
    config.inputs = (variables || []).reduce((acc, v) => {
      acc[v.name] = { type: "any", default: v.value };
      return acc;
    }, {});
        config.outputs = (outputs || []).reduce((acc, v) => {
      acc[v.name] = { type: "any", reactive: v.reactive || false };
      return acc;
    }, {});
    config.code = code || "";
  }

  // Remove any React runtime props that might have ended up in config
  const runtimeProps = ['nodeId', 'running', 'executing', 'isExecuting', 'skip',
    'onUpdate', 'openModal', 'onPlay', 'hasReactiveUpstream', 'onToggleSkip',
    'getCachedResult', 'label', 'description'];
  for (const prop of runtimeProps) {
    delete config[prop];
  }

  // Also clean up any accidental leftover from rest that shouldn't be in config
  // (only keep inputs, outputs, code for transform nodes)
  if (node.type === "transformNode") {
    const allowed = new Set(['inputs', 'outputs', 'code']);
    for (const key of Object.keys(config)) {
      if (!allowed.has(key)) {
        delete config[key];
      }
    }
  }

  return config;
}

/**
 * Serialize ReactFlow state → FlowDocument for saving
 */
export function serializeFlow(nodes, edges) {
  return {
    id: "flow-main",
    name: "Main Flow",
    version: FLOW_VERSION,
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.type,
      label: n.data?.label || n.type,
      description: n.data?.description || "",
      position: { x: n.position.x, y: n.position.y },
      config: serializeNodeConfig(n),
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      sourceHandle: e.sourceHandle || "output",
      target: e.target,
      targetHandle: e.targetHandle || "input",
    })),
  };
}

function deserializeNodeConfig(nodeType, config) {
  const base = {};

  if (nodeType === "transformNode") {
    // Convert inputs object back to variables array
    const inputs = config?.inputs || {};
    base.variables = Object.entries(inputs).map(([name, def]) => ({
      name,
      value: def?.default || "",
    }));
    // Convert outputs object back to outputs array
    const outputs = config?.outputs || {};
        base.outputs = Object.keys(outputs).map((name) => ({
      name,
      reactive: outputs[name]?.reactive || false,
    }));
    base.code = config?.code || "";
  }

  return base;
}

/**
 * Deserialize FlowDocument → ReactFlow nodes and edges for loading
 */
export function deserializeFlow(flow) {
  if (!flow || !flow.nodes) return { nodes: [], edges: [] };

  const nodes = flow.nodes.map((n) => ({
    id: n.id,
    type: n.type,
    position: { x: n.position.x, y: n.position.y },
    data: {
      label: n.label,
      description: n.description || "",
      ...deserializeNodeConfig(n.type, n.config),
    },
  }));

  // Build a color map from node types
  const EDGE_COLOR_MAP = {
    inputNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-green").trim(),
    llmNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-indigo").trim(),
    outputNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-amber").trim(),
    transformNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-purple").trim(),
  };

  const edges = (flow.edges || []).map((e) => {
    const sourceNode = nodes.find((n) => n.id === e.source);
    const color = EDGE_COLOR_MAP[sourceNode?.type] || "#3a3a3e";
    return {
      id: e.id,
      source: e.source,
      sourceHandle: e.sourceHandle,
      target: e.target,
      targetHandle: e.targetHandle,
      animated: true,
      style: { stroke: color, strokeWidth: 3 },
    };
  });

  return { nodes, edges };
}
