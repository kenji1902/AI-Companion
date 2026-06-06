import React from "react";
import { Handle, Position } from "reactflow";

const VAR_PREFIX = "var-";
const OUT_PREFIX = "out-";

/**
 * Combined input-output handle rows for the Splitter node.
 * Each row has one input handle (left) and one output handle (right).
 * The number of inputs always equals the number of outputs.
 * Each output passes through all input values as an object.
 *
 * Handles are rendered inside each row so they auto-align
 * with the row's vertical position.
 */
export function InputOutputHandles({
  variables,
  outputs,
  addRow,
  removeRow,
  updateVariable,
  updateOutput,
  accentColor = "pink",
}) {
  return (
    <div className="node-feature-section">
      <div className="node-feature-section-header">
        <span>Inputs / Outputs</span>
        <button
          className="node-feature-add-btn"
          onClick={addRow}
          title="Add input-output pair"
        >
          +
        </button>
      </div>
      {variables.length === 0 && (
        <div className="node-feature-empty-hint">No input-output pairs defined</div>
      )}
      {variables.map((v, i) => {
        const outName = outputs[i]?.name || `branch${i + 1}`;
        return (
          <div key={v.name} className="node-feature-variable-row node-feature-row-with-handle">
            {/* Input handle on the left */}
            <Handle
              type="target"
              position={Position.Left}
              id={`${VAR_PREFIX}${v.name}`}
            />
            <input
              className="node-feature-var-input"
              placeholder="input name"
              defaultValue={v.name}
              onBlur={(e) => updateVariable(i, "name", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            />
            <span className="node-feature-arrow">→</span>
            <input
              className="node-feature-var-input"
              placeholder="output name"
              defaultValue={outName}
              onBlur={(e) => updateOutput(i, "name", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            />
            {/* Output handle on the right */}
            <Handle
              type="source"
              position={Position.Right}
              id={`${OUT_PREFIX}${outName}`}
            />
            <button
              className="node-feature-remove-btn"
              onClick={() => removeRow(i)}
              title="Remove pair"
            >
              ×
            </button>
          </div>
        );
      })}
    </div>
  );
}

export { VAR_PREFIX, OUT_PREFIX };
