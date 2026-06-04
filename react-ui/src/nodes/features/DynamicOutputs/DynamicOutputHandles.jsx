import React from "react";
import { Handle, Position } from "reactflow";

const OUT_PREFIX = "out-";

/**
 * Renders:
 *   - Dynamic Handle elements for each output
 *   - The "Outputs" section UI with add/remove/edit rows
 *   - A reactive (λ) toggle button next to each output to mark it as a
 *     trigger output — when its value changes, downstream nodes re-execute.
 *
 * Handles are rendered inside each row so they auto-align
 * with the row's vertical position — no manual handleTop/gap calculation needed.
 */
export function DynamicOutputHandles({
  outputs,
  addOutput,
  removeOutput,
  updateOutput,
  accentColor = "purple",
}) {
  return (
    <>
      {/* Outputs section UI with inline handles */}
      <div className="node-feature-section">
        <div className="node-feature-section-header">
          <span>Outputs</span>
          <button
            className="node-feature-add-btn"
            onClick={addOutput}
            title="Add output variable"
          >
            +
          </button>
        </div>
        {outputs.length === 0 && (
          <div className="node-feature-empty-hint">No output variables</div>
        )}
        {outputs.map((v, i) => (
          <div key={v.name} className="node-feature-variable-row node-feature-row-with-handle">
            <Handle
              type="source"
              position={Position.Right}
              id={`${OUT_PREFIX}${v.name}`}
            />
            <input
              className="node-feature-var-input"
              placeholder="name"
              value={v.name}
              onChange={(e) => updateOutput(i, "name", e.target.value)}
            />
            <div className="node-feature-output-tag">output</div>
            <button
              className={`node-feature-trigger-btn ${v.reactive ? "active" : ""}`}
              onClick={() => updateOutput(i, "reactive", !v.reactive)}
              title={v.reactive ? "Trigger mode: on (value changes re-execute downstream)" : "Trigger mode: off"}
            >
              λ
            </button>
            <button
              className="node-feature-remove-btn"
              onClick={() => removeOutput(i)}
              title="Remove output"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </>
  );
}

export { OUT_PREFIX };

