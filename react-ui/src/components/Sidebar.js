import React from "react";
import "../styles/Sidebar.css";

const nodeTypesList = [
  { type: "inputNode", label: "Input", icon: "I", iconClass: "input-icon", desc: "Entry point" },
  { type: "llmNode", label: "LLM", icon: "AI", iconClass: "llm-icon", desc: "Language model" },
  { type: "transformNode", label: "Transform", icon: "T", iconClass: "transform-icon", desc: "Process data" },
  { type: "outputNode", label: "Output", icon: "O", iconClass: "output-icon", desc: "Result" },
];

const onDragStart = (event, nodeType) => {
  event.dataTransfer.setData("application/reactflow", nodeType);
  event.dataTransfer.effectAllowed = "move";
};

const SAVE_STATUS_LABELS = {
  saved: "Saved",
  saving: "Saving...",
  unsaved: "Unsaved changes",
  error: "Save error",
};

export default function Sidebar({
  selectedNode,
  updateNodeData,
  flowName,
  setFlowName,
  saveStatus,
  onSave,
}) {
  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="sidebar-logo">AC</div>
        <div>
          <h2>AI Companion</h2>
          <div className="sidebar-save-status">{SAVE_STATUS_LABELS[saveStatus]}</div>
        </div>
      </div>

      {/* Flow name */}
      <div className="sidebar-flow-name">
        <input
          className="sidebar-flow-name-input"
          placeholder="Flow name"
          value={flowName}
          onChange={(e) => setFlowName(e.target.value)}
        />
        <button
          className="sidebar-save-btn"
          onClick={onSave}
          title="Save now"
        >
          Save
        </button>
      </div>

      <div className="sidebar-section-title">Nodes</div>
      {nodeTypesList.map((n) => (
        <div
          key={n.type}
          className="draggable-node"
          draggable
          onDragStart={(e) => onDragStart(e, n.type)}
        >
          <div className={`node-icon ${n.iconClass}`}>{n.icon}</div>
          <div>
            <div>{n.label}</div>
            <div style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 1 }}>{n.desc}</div>
          </div>
        </div>
      ))}

      {selectedNode && selectedNode.type === "transformNode" && (
        <div className="node-config">
          <h4>Transform Config</h4>
          <label>
            Label
            <input
              type="text"
              value={selectedNode.data.label}
              onChange={(e) =>
                updateNodeData(selectedNode.id, { label: e.target.value })
              }
            />
          </label>
          <div style={{ marginTop: 12 }}>
            <label>
              Variables
              <div style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 2 }}>
                Add/edit variables inside the node. Each variable creates an input handle.
              </div>
            </label>
          </div>
        </div>
      )}

      {selectedNode && selectedNode.type !== "transformNode" && (
        <div className="node-config">
          <h4>Configure</h4>
          <label>
            Label
            <input
              type="text"
              value={selectedNode.data.label}
              onChange={(e) =>
                updateNodeData(selectedNode.id, { label: e.target.value })
              }
            />
          </label>
        </div>
      )}
    </aside>
  );
}
