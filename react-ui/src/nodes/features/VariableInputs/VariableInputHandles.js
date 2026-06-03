import React from "react";
import { Handle, Position } from "reactflow";

const VAR_PREFIX = "var-";
const DEFAULT_HANDLE_TOP = 159;
const DEFAULT_HANDLE_GAP = 31;

/**
 * Renders:
 *   - Dynamic Handle elements for each variable input
 *   - The "Inputs" section UI with add/remove/edit rows
 *
 * @param {number} handleTop - Top position of the first handle (default 166)
 * @param {number} handleGap - Vertical gap between handles (default 31)
 */
export function VariableInputHandles({
  variables,
  addVariable,
  removeVariable,
  updateVariable,
  handleTop = DEFAULT_HANDLE_TOP,
  handleGap = DEFAULT_HANDLE_GAP,
  accentColor = "purple",
}) {
  return (
    <>
      {/* Dynamic input handles */}
      {variables.map((v, i) => (
        <Handle
          key={v.name}
          type="target"
          position={Position.Left}
          id={`${VAR_PREFIX}${v.name}`}
          style={{ top: handleTop + i * handleGap }}
        />
      ))}

      {/* Inputs section UI */}
      <div className="node-feature-section">
        <div className="node-feature-section-header">
          <span>Inputs</span>
          <button
            className="node-feature-add-btn"
            onClick={addVariable}
            title="Add input variable"
          >
            +
          </button>
        </div>
        {variables.length === 0 && (
          <div className="node-feature-empty-hint">No input variables</div>
        )}
        {variables.map((v, i) => (
          <div key={i} className="node-feature-variable-row">
            <input
              className="node-feature-var-input"
              placeholder="name"
              value={v.name}
              onChange={(e) => updateVariable(i, "name", e.target.value)}
            />
            <input
              className="node-feature-var-input"
              placeholder="value"
              value={v.value}
              onChange={(e) => updateVariable(i, "value", e.target.value)}
            />
            <button
              className="node-feature-remove-btn"
              onClick={() => removeVariable(i)}
              title="Remove variable"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </>
  );
}

export { VAR_PREFIX };
