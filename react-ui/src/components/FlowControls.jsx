import React from "react";
import { useReactFlow } from "reactflow";
import { ZoomIn, ZoomOut, Maximize, MousePointer2, Hand } from "lucide-react";

/**
 * Custom controls panel — replaces the built-in <Controls />.
 * Includes zoom in/out, fit view, and pointer/hand tool toggle all in one panel.
 */
export default function FlowControls({ tool, setTool }) {
  const { zoomIn, zoomOut, fitView } = useReactFlow();

  return (
    <div className="flow-controls-panel">
      {/* Zoom buttons */}
      <button className="flow-controls-btn" onClick={() => zoomIn()} title="Zoom in">
        <ZoomIn size={16} strokeWidth={2} />
      </button>
      <button className="flow-controls-btn" onClick={() => zoomOut()} title="Zoom out">
        <ZoomOut size={16} strokeWidth={2} />
      </button>
      <button className="flow-controls-btn" onClick={() => fitView()} title="Fit view">
        <Maximize size={16} strokeWidth={2} />
      </button>

      <div className="flow-controls-divider" />

      {/* Tool toggle */}
      <button
        className={`flow-controls-btn ${tool === "pointer" ? "active" : ""}`}
        onClick={() => setTool("pointer")}
        title="Select tool (drag to select)"
      >
        <MousePointer2 size={16} strokeWidth={2} />
      </button>
      <button
        className={`flow-controls-btn ${tool === "hand" ? "active" : ""}`}
        onClick={() => setTool("hand")}
        title="Hand tool (drag to pan, hold Space to temporarily activate)"
      >
        <Hand size={16} strokeWidth={2} />
      </button>
    </div>
  );
}
