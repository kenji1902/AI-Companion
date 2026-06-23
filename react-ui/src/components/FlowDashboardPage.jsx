import React, { useState, useEffect, useCallback, useMemo } from "react";
import { listFlows, loadFlowById, deleteFlowById } from "../services/api";
import { deserializeFlow } from "../services/serializer";
import {
  Plus, Trash2, AlertTriangle, FolderOpen, ArrowLeft, Check,
} from "lucide-react";
import "../styles/flowDashboardPage.css";

// ─── Color map for node types (matches App.css variables) ───
const NODE_COLORS = {
  inputNode: "#30d158",
  llmNode: "#5e5ce6",
  outputNode: "#ff9f0a",
  transformNode: "#bf5af2",
  splitterNode: "#ff375f",
  joinNode: "#64d2ff",
  voiceNode: "#64d2ff",
  scopeNode: "#5e5ce6",
};

/**
 * Miniature canvas preview rendered as SVG.
 * Shows nodes as colored dots and edges as lines,
 * mimicking ReactFlow's MiniMap look.
 */
function FlowMinimap({ nodes, edges }) {
  const svgWidth = 240;
  const svgHeight = 160;
  const padding = 16;

  const { viewBox, scaledNodes, scaledEdges } = useMemo(() => {
    if (!nodes || nodes.length === 0) {
      return { viewBox: `0 0 ${svgWidth} ${svgHeight}`, scaledNodes: [], scaledEdges: [] };
    }

    // Find bounds
    const positions = nodes.map((n) => n.position || { x: 0, y: 0 });
    const xs = positions.map((p) => p.x);
    const ys = positions.map((p) => p.y);
    const minX = Math.min(...xs);
    const minY = Math.min(...ys);
    const maxX = Math.max(...xs);
    const maxY = Math.max(...ys);

    let contentW = Math.max(maxX - minX, 1);
    let contentH = Math.max(maxY - minY, 1);

    // Available drawing area
    const drawW = svgWidth - padding * 2;
    const drawH = svgHeight - padding * 2;

    const scale = Math.min(drawW / contentW, drawH / contentH);

    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;

    const scaledNodes = nodes.map((n) => {
      const pos = n.position || { x: 0, y: 0 };
      const sx = (pos.x - cx) * scale + svgWidth / 2;
      const sy = (pos.y - cy) * scale + svgHeight / 2;
      const color = NODE_COLORS[n.type] || "#666";
      return { ...n, sx, sy, color, r: Math.max(3, scale * 8) };
    });

    const nodeMap = new Map(scaledNodes.map((n) => [n.id, n]));
    const scaledEdges = edges
      .filter((e) => nodeMap.has(e.source) && nodeMap.has(e.target))
      .map((e) => ({
        x1: nodeMap.get(e.source).sx,
        y1: nodeMap.get(e.source).sy,
        x2: nodeMap.get(e.target).sx,
        y2: nodeMap.get(e.target).sy,
        color: nodeMap.get(e.source).color,
      }));

    return { viewBox: `0 0 ${svgWidth} ${svgHeight}`, scaledNodes, scaledEdges };
  }, [nodes, edges]);

  return (
    <svg
      className="flow-minimap-svg"
      viewBox={viewBox}
      width="100%"
      height="100%"
      preserveAspectRatio="xMidYMid meet"
    >
      {/* Canvas background */}
      <rect x="0" y="0" width={svgWidth} height={svgHeight} fill="#19191b" rx="6" />

      {/* Dot grid background */}
      <defs>
        <pattern id="dotGrid" width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="8" cy="8" r="0.8" fill="#2c2c30" />
        </pattern>
      </defs>
      <rect x="0" y="0" width={svgWidth} height={svgHeight} fill="url(#dotGrid)" rx="6" />

      {/* Edges */}
      {scaledEdges.map((e, i) => (
        <line
          key={`edge-${i}`}
          x1={e.x1}
          y1={e.y1}
          x2={e.x2}
          y2={e.y2}
          stroke={e.color}
          strokeWidth={1.5}
          opacity={0.6}
        />
      ))}

      {/* Nodes */}
      {scaledNodes.map((n) => (
        <circle
          key={n.id}
          cx={n.sx}
          cy={n.sy}
          r={n.r}
          fill={n.color}
          opacity={0.9}
          stroke="#1e1e21"
          strokeWidth={1}
        />
      ))}

      {nodes.length === 0 && (
        <text
          x={svgWidth / 2}
          y={svgHeight / 2}
          textAnchor="middle"
          fill="#6b6b72"
          fontSize="11"
          fontWeight="600"
          fontFamily="Inter, sans-serif"
        >
          empty
        </text>
      )}
    </svg>
  );
}

/**
 * FlowDashboardPage — Full-page Procreate-style gallery of saved flows.
 * Accessed via ?view=dashboard query param.
 *
 * Supports two modes:
 *   1. Normal browsing — click a flow to open it
 *   2. Select mode (?selectFlow=1&returnFlow=X&returnNode=Y&selectedFlow=Z)
 *      — click a flow to assign it back to the requesting ScopeNode
 */
export default function FlowDashboardPage({ onNavigateToFlow, onClose }) {
  const [flows, setFlows] = useState([]);
  const [flowPreviews, setFlowPreviews] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState(null);

  // ─── Parse selectFlow mode from URL params ───
  const searchParams =
    typeof window !== "undefined" ? new URLSearchParams(window.location.search) : new URLSearchParams();
  const isSelectMode = searchParams.get("selectFlow") === "1";
  const returnFlow = searchParams.get("returnFlow") || "";
  const returnNode = searchParams.get("returnNode") || "";
  const selectedFlowId = searchParams.get("selectedFlow") || "";

  // Fetch the list of flows
  const fetchFlows = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listFlows();
      setFlows(data || []);
      return data || [];
    } catch (err) {
      setError(err.message);
      setFlows([]);
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  // Load flow previews (nodes + edges for minimap)
  const loadPreviews = useCallback(async (flowList) => {
    const previews = {};
    await Promise.all(
      flowList.map(async (flow) => {
        try {
          const full = await loadFlowById(flow.id);
          if (full && full.nodes) {
            const { nodes, edges } = deserializeFlow(full);
            previews[flow.id] = { nodes, edges };
          }
        } catch {
          // Skip previews for flows that fail to load
        }
      })
    );
    setFlowPreviews(previews);
  }, []);

  // Fetch on mount
  useEffect(() => {
    fetchFlows().then((data) => loadPreviews(data));
  }, [fetchFlows, loadPreviews]);

  // Handle loading a flow (normal mode)
  const handleLoadFlow = useCallback(
    (flowId) => {
      onNavigateToFlow?.(flowId);
    },
    [onNavigateToFlow]
  );

  // Handle selecting a flow (select mode) — navigate back to the parent flow
  // with assignFlow params so the ScopeNode gets updated
  const handleSelectFlow = useCallback(
    (flowMeta) => {
      if (!returnFlow) return;
      const url = new URL(window.location.href);
      url.searchParams.set("flow", returnFlow);
      url.searchParams.set("assignFlow", flowMeta.id);
      url.searchParams.set("assignFlowName", flowMeta.name || flowMeta.id);
      url.searchParams.set("returnNode", returnNode);
      url.searchParams.delete("view");
      url.searchParams.delete("selectFlow");
      url.searchParams.delete("returnFlow");
      url.searchParams.delete("selectedFlow");
      window.location.href = url.toString();
    },
    [returnFlow, returnNode]
  );

  // Custom back action depending on mode
  const handleBack = useCallback(() => {
    if (isSelectMode && returnFlow) {
      // Go back to the parent flow without selecting
      const url = new URL(window.location.href);
      url.searchParams.set("flow", returnFlow);
      url.searchParams.delete("view");
      url.searchParams.delete("selectFlow");
      url.searchParams.delete("returnFlow");
      url.searchParams.delete("returnNode");
      url.searchParams.delete("selectedFlow");
      window.location.href = url.toString();
    } else {
      onClose?.();
    }
  }, [isSelectMode, returnFlow, onClose]);

  // Handle deleting a flow
  const handleDeleteFlow = useCallback(
    async (flowMeta) => {
      try {
        await deleteFlowById(flowMeta.id);
        setFlows((prev) => prev.filter((f) => f.id !== flowMeta.id));
        setFlowPreviews((prev) => {
          const next = { ...prev };
          delete next[flowMeta.id];
          return next;
        });
        setDeleteConfirm(null);
      } catch (err) {
        setDeleteConfirm(null);
      }
    },
    []
  );

  // Handle new flow
  const handleNewFlow = useCallback(() => {
    const newId = `flow-${Date.now()}`;
    onNavigateToFlow?.(newId);
  }, [onNavigateToFlow]);

  const totalFlows = flows.length;

  return (
    <div className={`fdp-root ${isSelectMode ? "fdp-select-mode" : ""}`}>
      {/* ─── Top Bar ─── */}
      <div className="fdp-topbar">
        <button className="fdp-back-btn" onClick={handleBack} title="Back to editor">
          <ArrowLeft size={18} />
        </button>
        <div className="fdp-topbar-title">
          <h1>{isSelectMode ? "Select a Flow" : "My Flows"}</h1>
          <span className="fdp-flow-count">
            {isSelectMode ? `Pick one for the Scope node` : `${totalFlows} flow${totalFlows !== 1 ? "s" : ""}`}
          </span>
        </div>
        {!isSelectMode && (
          <button className="fdp-new-btn" onClick={handleNewFlow}>
            <Plus size={16} />
            New Flow
          </button>
        )}
      </div>

      {/* ─── Gallery Grid ─── */}
      <div className="fdp-gallery">
        {loading && (
          <div className="fdp-status">
            <span className="fdp-status-spinner" />
            Loading flows...
          </div>
        )}

        {!loading && error && (
          <div className="fdp-status fdp-status-error">
            <AlertTriangle size={32} />
            <div className="fdp-status-text">Could not load flows</div>
            <div className="fdp-status-hint">{error}</div>
          </div>
        )}

        {!loading && !error && totalFlows === 0 && (
          <div className="fdp-status fdp-status-empty">
            <FolderOpen size={48} />
            <div className="fdp-status-text">No saved flows yet</div>
            <div className="fdp-status-hint">
              {isSelectMode
                ? "Create a flow first, then come back to select it"
                : "Create a flow and save it — it will appear here"}
            </div>
            {!isSelectMode && (
              <button className="fdp-empty-new-btn" onClick={handleNewFlow}>
                <Plus size={14} />
                Create your first flow
              </button>
            )}
          </div>
        )}

        {!loading &&
          !error &&
          flows.map((flow) => {
            const preview = flowPreviews[flow.id];
            const nodeCount = preview?.nodes?.length || 0;
            const edgeCount = preview?.edges?.length || 0;
            const isSelected = isSelectMode && flow.id === selectedFlowId;

            return (
              <div
                key={flow.id}
                className={`fdp-card ${isSelected ? "fdp-card-selected" : ""} ${isSelectMode ? "fdp-card-selectable" : ""}`}
                onClick={() => {
                  if (isSelectMode) {
                    handleSelectFlow(flow);
                  } else {
                    handleLoadFlow(flow.id);
                  }
                }}
              >
                {/* Minimap */}
                <div className="fdp-card-preview">
                  <FlowMinimap
                    nodes={preview?.nodes || []}
                    edges={preview?.edges || []}
                  />
                  {isSelected && (
                    <div className="fdp-card-selected-badge">
                      <Check size={16} strokeWidth={3} />
                    </div>
                  )}
                </div>

                {/* Info */}
                <div className="fdp-card-info">
                  <div className="fdp-card-name">{flow.name || "Untitled"}</div>
                  <div className="fdp-card-id">{flow.id}</div>
                  <div className="fdp-card-meta">
                    <span>{nodeCount} node{nodeCount !== 1 ? "s" : ""}</span>
                    <span>·</span>
                    <span>{edgeCount} edge{edgeCount !== 1 ? "s" : ""}</span>
                    {flow.version && (
                      <>
                        <span>·</span>
                        <span>v{flow.version}</span>
                      </>
                    )}
                    {isSelected && (
                      <>
                        <span>·</span>
                        <span className="fdp-current-badge">current</span>
                      </>
                    )}
                  </div>
                </div>

                {/* Actions overlay */}
                <div className="fdp-card-actions">
                  {isSelectMode ? (
                    <button
                      className="fdp-card-select-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleSelectFlow(flow);
                      }}
                      title="Assign this flow to the Scope node"
                    >
                      {isSelected ? "Selected" : "Select"}
                    </button>
                  ) : (
                    <button
                      className="fdp-card-delete-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        setDeleteConfirm(flow);
                      }}
                      title="Delete flow"
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
      </div>

      {/* ─── Delete Confirmation ─── */}
      {deleteConfirm && (
        <div className="fdp-confirm-overlay" onClick={() => setDeleteConfirm(null)}>
          <div className="fdp-confirm" onClick={(e) => e.stopPropagation()}>
            <AlertTriangle size={24} className="fdp-confirm-icon" />
            <p>
              Delete <strong>"{deleteConfirm.name}"</strong>?
            </p>
            <p className="fdp-confirm-hint">This cannot be undone.</p>
            <div className="fdp-confirm-actions">
              <button
                className="fdp-confirm-cancel"
                onClick={() => setDeleteConfirm(null)}
              >
                Cancel
              </button>
              <button
                className="fdp-confirm-delete"
                onClick={() => handleDeleteFlow(deleteConfirm)}
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
