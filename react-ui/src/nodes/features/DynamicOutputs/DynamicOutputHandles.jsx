import React from "react";
import { Handle, Position } from "reactflow";

const OUT_PREFIX = "out-";
const ASYNC_OUT_PREFIX = "async-out-";

/**
 * Renders:
 *   - Dynamic Handle elements for each output
 *   - The "Outputs" section UI with add/remove/edit rows
 *
 * When asyncMode is true, handles use "async-out-<name>" IDs and show "async output" tag.
 * When asyncMode is false, handles use "out-<name>" IDs and show "output" tag.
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
  asyncMode = false,
}) {
  const prefix = asyncMode ? ASYNC_OUT_PREFIX : OUT_PREFIX;
  const tagLabel = asyncMode ? "async output" : "output";
  const handleClassName = asyncMode ? "async-handle" : "";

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
              id={`${prefix}${v.name}`}
              className={handleClassName}
            />
            <input
              className="node-feature-var-input"
              placeholder="name"
              defaultValue={v.name}
              onBlur={(e) => updateOutput(i, "name", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            />
            <div className="node-feature-output-tag">{tagLabel}</div>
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

export { OUT_PREFIX, ASYNC_OUT_PREFIX };
