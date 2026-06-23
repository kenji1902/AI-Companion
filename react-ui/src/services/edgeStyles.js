/**
 * Edge style helpers.
 * Computes edge colors based on the source node type.
 */

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

const EDGE_COLORS = {};

function refreshEdgeColors() {
  EDGE_COLORS.inputNode = cssVar("--accent-green");
  EDGE_COLORS.llmNode = cssVar("--accent-indigo");
  EDGE_COLORS.outputNode = cssVar("--accent-amber");
  EDGE_COLORS.transformNode = cssVar("--accent-purple");
  EDGE_COLORS.splitterNode = cssVar("--accent-pink");
  EDGE_COLORS.joinNode = cssVar("--accent-cyan");
  EDGE_COLORS.voiceNode = cssVar("--accent-cyan");
  EDGE_COLORS.scopeNode = "#5b8def";
  EDGE_COLORS.collectorNode = cssVar("--accent-pink");
}

refreshEdgeColors();

export function getEdgeStyle(sourceNode) {
  const color = EDGE_COLORS[sourceNode?.type] || cssVar("--border-muted");
  return { stroke: color, strokeWidth: 3 };
}
