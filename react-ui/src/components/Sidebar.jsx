import React from "react";
import "../styles/Sidebar.css";
import { ArrowUpFromDot, Bot, ArrowLeftRight, ArrowDownToDot, GitFork, GitMerge, Volume2, FolderOpen, Box, Database, ArrowLeft } from "lucide-react";

const ICON_MAP = {
  inputNode: ArrowUpFromDot,
  llmNode: Bot,
  transformNode: ArrowLeftRight,
  outputNode: ArrowDownToDot,
  splitterNode: GitFork,
  joinNode: GitMerge,
  voiceNode: Volume2,
  scopeNode: Box,
  collectorNode: Database,
};

const nodeTypesList = [
  { type: "inputNode", label: "Input", iconClass: "input-icon", desc: "Multi-source perception hub" },
  { type: "llmNode", label: "LLM", iconClass: "llm-icon", desc: "Language model" },
  { type: "transformNode", label: "Transform", iconClass: "transform-icon", desc: "Process data" },
  { type: "splitterNode", label: "Splitter", iconClass: "splitter-icon", desc: "Fan-out to parallel branches" },
  { type: "joinNode", label: "Join", iconClass: "join-icon", desc: "Merge parallel results" },
  { type: "voiceNode", label: "Voice", iconClass: "voice-icon", desc: "Text-to-speech (TTS)" },
  { type: "outputNode", label: "Output", iconClass: "output-icon", desc: "Result" },
  { type: "scopeNode", label: "Scope", iconClass: "scope-icon", desc: "Subgraph container with {{Node_Blocks}}" },
  { type: "collectorNode", label: "Collector", iconClass: "collector-icon", desc: "Aggregate source threads" },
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
  flowName,
  setFlowName,
  nameError,
  saveStatus,
  onSave,
  onPlayAll,
  isExecuting,
}) {
  // Read scope mode params directly from URL
  const searchParams = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : new URLSearchParams();
  const isScopeMode = searchParams.get("scopemode") === "1";
  const parentFlowId = searchParams.get("parent") || "";

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="sidebar-logo">AC</div>
        <div>
          <h2>{isScopeMode ? "Scope Editor" : "AI Companion"}</h2>
          <div className="sidebar-save-status">{SAVE_STATUS_LABELS[saveStatus]}</div>
        </div>
      </div>

      {/* Flow name */}
      <div className="sidebar-flow-name">
        <input
          className={`sidebar-flow-name-input${nameError ? " sidebar-flow-name-error" : ""}`}
          placeholder="Flow name"
          value={flowName}
          onChange={(e) => setFlowName(e.target.value)}
          title={nameError || ""}
        />
        <button
          className="sidebar-save-btn"
          onClick={onSave}
          title="Save now"
        >
          Save
        </button>
      </div>
      {nameError && <div className="sidebar-flow-name-error-msg">{nameError}</div>}

      {/* Scope mode: back to parent flow button */}
      {isScopeMode ? (
        <div className="sidebar-flows-btn-row">
          <button
            className="sidebar-flows-btn"
            onClick={() => {
              if (parentFlowId) {
                window.location.href = `/?flow=${parentFlowId}`;
              } else {
                window.close();
              }
            }}
            title="Go back to the parent flow"
          >
          <ArrowLeft size={14} />
            Back to {parentFlowId}
          </button>
        </div>
      ) : (
        <div className="sidebar-flows-btn-row">
          <button
            className="sidebar-flows-btn"
            onClick={() => {
              const url = new URL(window.location.href);
              url.searchParams.set("view", "dashboard");
              window.location.href = url.toString();
            }}
            title="Browse and manage saved flows"
          >
            <FolderOpen size={14} />
            Flows
          </button>
        </div>
      )}

      {/* Run all button */}
      <div className="sidebar-run-all">
        <button
          className="run-all-btn"
          onClick={onPlayAll}
          disabled={isExecuting}
          title={isExecuting ? "Running..." : "Run entire flow"}
        >
          {isExecuting ? "⟳" : "▶"} Run All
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
          <div className={`node-icon ${n.iconClass}`}>
            {React.createElement(ICON_MAP[n.type], { size: 16, strokeWidth: 3 })}
          </div>
          <div>
            <div>{n.label}</div>
            <div style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 1 }}>{n.desc}</div>
          </div>
        </div>
      ))}
    </aside>
  );
}
