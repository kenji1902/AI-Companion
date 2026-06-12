import React, { useState, useEffect, useCallback } from "react";
import { listFlows, loadFlowById, deleteFlowById, saveFlow } from "../services/api";
import { serializeFlow, deserializeFlow } from "../services/serializer";
import { GitBranch, FolderOpen, X, Trash2, Plus, AlertTriangle } from "lucide-react";
import "../styles/flowsDashboard.css";

/**
 * FlowsDashboard — a modal that lists all saved flows,
 * allows selecting/loading them, deleting, or creating a new one.
 *
 * @param {object} props
 * @param {boolean} props.show - Whether the dashboard is visible
 * @param {function} props.onClose - Called to close the dashboard
 * @param {function} props.onLoadFlow - Called with (nodes, edges, flowName) when a flow is loaded
 * @param {object} props.nodesRef - Ref to current nodes (for saving "new" flow)
 * @param {object} props.edgesRef - Ref to current edges
 * @param {string} props.currentFlowId - The currently loaded flow ID
 */
export default function FlowsDashboard({
  show,
  onClose,
  onLoadFlow,
  nodesRef,
  edgesRef,
  currentFlowId,
}) {
  const [flows, setFlows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState(null);
  const [toast, setToast] = useState(null);

  // Helper to show a brief toast notification
  const showToast = useCallback((message, type = "success") => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 2500);
  }, []);

  // Fetch the list of flows
  const fetchFlows = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listFlows();
      setFlows(data || []);
    } catch (err) {
      setError(err.message);
      setFlows([]);
    } finally {
      setLoading(false);
    }
  }, []);

  // Load flow list when modal opens
  useEffect(() => {
    if (show) {
      fetchFlows();
    }
  }, [show, fetchFlows]);

  // Handle loading a flow
  const handleLoadFlow = useCallback(
    async (flowMeta) => {
      try {
        const flow = await loadFlowById(flowMeta.id);
        if (!flow || !flow.nodes) {
          showToast(`Flow "${flowMeta.name}" has no data`, "error");
          return;
        }
        const { nodes, edges } = deserializeFlow(flow);
        onLoadFlow(nodes, edges, flow.name || flowMeta.name, flowMeta.id);
        onClose();
        showToast(`Loaded "${flowMeta.name}"`);
      } catch (err) {
        showToast(`Failed to load flow: ${err.message}`, "error");
      }
    },
    [onLoadFlow, onClose, showToast]
  );

  // Handle deleting a flow
  const handleDeleteFlow = useCallback(
    async (flowMeta) => {
      try {
        await deleteFlowById(flowMeta.id);
        setFlows((prev) => prev.filter((f) => f.id !== flowMeta.id));
        setDeleteConfirm(null);
        showToast(`Deleted "${flowMeta.name}"`);
      } catch (err) {
        showToast(`Failed to delete flow: ${err.message}`, "error");
        setDeleteConfirm(null);
      }
    },
    [showToast]
  );

  // Handle "New Flow" - create a new blank flow with a unique ID
  const handleNewFlow = useCallback(() => {
    const newId = `flow-${Date.now()}`;
    onLoadFlow([], [], "Untitled Flow", newId);
    onClose();
    showToast("New flow created");
  }, [onLoadFlow, onClose, showToast]);

  if (!show) return null;

  return (
    <>
      <div className="flows-dashboard-overlay" onClick={onClose}>
        <div className="flows-dashboard" onClick={(e) => e.stopPropagation()}>
          {/* ─── Header ─── */}
          <div className="flows-dashboard-header">
            <h2>Flows Dashboard</h2>
            <div className="header-actions">
              <button className="flows-dashboard-close-btn" onClick={onClose} title="Close">
                <X size={18} />
              </button>
            </div>
          </div>

          {/* ─── Flow List ─── */}
          <div className="flows-dashboard-list">
            {loading && (
              <div className="flows-dashboard-loading">Loading flows...</div>
            )}

            {!loading && error && (
              <div className="flows-dashboard-empty">
                <AlertTriangle size={32} className="flows-dashboard-empty-icon" />
                <div className="flows-dashboard-empty-text">Could not load flows</div>
                <div className="flows-dashboard-empty-hint">{error}</div>
              </div>
            )}

            {!loading && !error && flows.length === 0 && (
              <div className="flows-dashboard-empty">
                <FolderOpen size={40} className="flows-dashboard-empty-icon" />
                <div className="flows-dashboard-empty-text">No saved flows yet</div>
                <div className="flows-dashboard-empty-hint">
                  Build a flow and save it — it will appear here
                </div>
              </div>
            )}

            {!loading &&
              !error &&
              flows.map((flow) => (
                <div
                  key={flow.id}
                  className={`flow-dashboard-item ${
                    flow.id === currentFlowId ? "active" : ""
                  }`}
                >
                  <div className="flow-dashboard-item-icon">
                    <GitBranch size={20} strokeWidth={2.5} />
                  </div>
                  <div className="flow-dashboard-item-info">
                    <div className="flow-dashboard-item-name">{flow.name}</div>
                    <div className="flow-dashboard-item-meta">
                      <span>ID: {flow.id}</span>
                      <span>v{flow.version || "1.0"}</span>
                      {flow.id === currentFlowId && <span>● Current</span>}
                    </div>
                  </div>
                  <div className="flow-dashboard-item-actions">
                    <button
                      className="flow-dashboard-load-btn"
                      onClick={() => handleLoadFlow(flow)}
                    >
                      Load
                    </button>
                    <button
                      className="flow-dashboard-delete-btn"
                      onClick={() => setDeleteConfirm(flow)}
                      title="Delete flow"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
          </div>

          {/* ─── Footer ─── */}
          <div className="flows-dashboard-footer">
            <span>{flows.length} flow{flows.length !== 1 ? "s" : ""} saved</span>
            <button className="flows-dashboard-new-btn" onClick={handleNewFlow}>
              <Plus size={14} />
              New Flow
            </button>
          </div>

          {/* ─── Delete Confirmation Overlay ─── */}
          {deleteConfirm && (
            <div className="flows-dashboard-confirm-overlay">
              <div className="flows-dashboard-confirm">
                <p>
                  Delete <strong>"{deleteConfirm.name}"</strong>?
                  <br />
                  <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    This cannot be undone.
                  </span>
                </p>
                <div className="flows-dashboard-confirm-actions">
                  <button
                    className="flows-dashboard-confirm-cancel"
                    onClick={() => setDeleteConfirm(null)}
                  >
                    Cancel
                  </button>
                  <button
                    className="flows-dashboard-confirm-delete"
                    onClick={() => handleDeleteFlow(deleteConfirm)}
                  >
                    Delete
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ─── Toast ─── */}
      {toast && (
        <div className={`flows-dashboard-toast ${toast.type}`}>
          {toast.message}
        </div>
      )}
    </>
  );
}
