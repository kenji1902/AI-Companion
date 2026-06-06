import React from "react";
import { Handle, Position } from "reactflow";

const VAR_PREFIX = "var-";

/**
 * Renders:
 *   - Dynamic Handle elements for each variable input
 *   - The "Inputs" section UI with add/remove/edit rows
 *
 * Handles are rendered inside each row so they auto-align
 * with the row's vertical position — no manual handleTop/gap calculation needed.
 */
export function VariableInputHandles({
  variables,
  addVariable,
  removeVariable,
  updateVariable,
  accentColor = "purple",
}) {
  return (
    <>
      {/* Inputs section UI with inline handles */}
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
          <div key={v.name} className="node-feature-variable-row node-feature-row-with-handle">
            <Handle
              type="target"
              position={Position.Left}
              id={`${VAR_PREFIX}${v.name}`}
            />
            <input
              className="node-feature-var-input"
              placeholder="name"
              defaultValue={v.name}
              onBlur={(e) => updateVariable(i, "name", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            />
            <input
              className="node-feature-var-input"
              placeholder="value"
              defaultValue={v.value}
              onBlur={(e) => updateVariable(i, "value", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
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
