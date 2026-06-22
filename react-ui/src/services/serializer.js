/**
 * Convert ReactFlow nodes + edges → FlowDocument JSON
 * This is the canonical schema shared with the backend.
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
 *
 * Serialization is modular — each node type's executor provides
 * serializeConfig(node) and deserializeConfig(config) methods.
 * See src/nodes/index.js executors.
 */

import { executors } from "../nodes";

const FLOW_VERSION = "1.0";

/**
 * Serialize ReactFlow state → FlowDocument for saving.
 * Delegates to each node's executor.serializeConfig() if available.
 *
 * @param {object[]} nodes - ReactFlow nodes
 * @param {object[]} edges - ReactFlow edges
 * @param {string} [flowId] - Optional flow ID (defaults to "flow-main")
 */
export function serializeFlow(nodes, edges, flowId) {
  return {
    id: flowId || "flow-main",
    name: "Main Flow",
    version: FLOW_VERSION,
    nodes: nodes.map((n) => {
      const executor = executors[n.type];
      const nodeSpecificConfig = executor?.serializeConfig?.(n) || {};

      return {
        id: n.id,
        type: n.type,
        label: n.data?.label || n.type,
        description: n.data?.description || "",
        position: { x: n.position.x, y: n.position.y },
        skip: n.data?.skip || false,
        config: nodeSpecificConfig,
      };
    }),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      sourceHandle: e.sourceHandle || "output",
      target: e.target,
      targetHandle: e.targetHandle || "input",
    })),
  };
}

/**
 * Deserialize FlowDocument → ReactFlow nodes and edges for loading.
 * Delegates to each node's executor.deserializeConfig() if available.
 */
export function deserializeFlow(flow) {
  if (!flow || !flow.nodes) return { nodes: [], edges: [] };

  const nodes = flow.nodes.map((n) => {
    const executor = executors[n.type];
    const nodeSpecificData = executor?.deserializeConfig?.(n.config) || {};

    return {
      id: n.id,
      type: n.type,
      position: { x: n.position.x, y: n.position.y },
      data: {
        label: n.label,
        description: n.description || "",
        skip: n.skip || false,
        ...nodeSpecificData,
      },
    };
  });

  // Build a color map from node types
  const EDGE_COLOR_MAP = {
    inputNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-green").trim(),
    llmNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-indigo").trim(),
    outputNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-amber").trim(),
    transformNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-purple").trim(),
    splitterNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-pink").trim(),
    joinNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-cyan").trim(),
    voiceNode: getComputedStyle(document.documentElement).getPropertyValue("--accent-cyan").trim(),
  };

  // Build a map of node variables for edge validation
  const nodeVarMap = {};
  for (const n of nodes) {
    const inputs = n.data?.variables || [];
    const vars = new Set(inputs.map(v => v.name));
    // Also check deserialized config inputs for scope/other nodes
    const configInputs = flow.nodes.find(fn => fn.id === n.id)?.config?.inputs || {};
    Object.keys(configInputs).forEach(k => vars.add(k));
    nodeVarMap[n.id] = vars;
  }

  const edges = (flow.edges || []).filter((e) => {
    // Validate var- handles against the target node's declared variables.
    // This prevents stale edges when a variable input is renamed or deleted.
    if (e.targetHandle && e.targetHandle.startsWith("var-")) {
      const varName = e.targetHandle.slice(4);
      const targetVars = nodeVarMap[e.target];
      if (targetVars && !targetVars.has(varName)) {
        console.warn(`[Serializer] Dropping stale edge: ${e.source}[${e.sourceHandle}] -> ${e.target}[${e.targetHandle}] (variable "${varName}" not found)`);
        return false;
      }
    }
    return true;
  }).map((e) => {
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

