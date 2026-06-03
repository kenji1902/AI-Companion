import React from "react";
import { Handle, Position } from "reactflow";

const OUT_PREFIX = "out-";
const DEFAULT_HANDLE_TOP = 337;
const DEFAULT_HANDLE_GAP = 31;

/**
 * Renders:
 *   - Dynamic Handle elements for each output
 *   - The "Outputs" section UI with add/remove/edit rows
 *
 * @param {number} handleTop - Top position of the first handle (default 337)
 * @param {number} handleGap - Vertical gap between handles (default 31)
 */
export function DynamicOutputHandles({
  outputs,
  addOutput,
  removeOutput,
  updateOutput,
  handleTop = DEFAULT_HANDLE_TOP,
  handleGap = DEFAULT_HANDLE_GAP,
  accentColor = "purple",
}) {
  return (
    <>
      {/* Dynamic output handles */}
      {outputs.map((v, i) => (
        <Handle
          key={v.name}
          type="source"
          position={Position.Right}
          id={`${OUT_PREFIX}${v.name}`}
          style={{ top: handleTop + i * handleGap }}
        />
      ))}

      {/* Outputs section UI */}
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
          <div key={i} className="node-feature-variable-row">
            <input
              className="node-feature-var-input"
              placeholder="name"
              value={v.name}
              onChange={(e) => updateOutput(i, "name", e.target.value)}
            />
            <div className="node-feature-output-tag">output</div>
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
