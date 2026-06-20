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
 * Each output row also has a "skip if None" toggle switch — when enabled, if the
 * transform code produces None for this output, all downstream nodes connected
 * to this output handle are skipped at runtime (they don't execute).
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
          <React.Fragment key={v.name}>
            <div className="node-feature-variable-row node-feature-row-with-handle">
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
              {/* skip if None toggle — below the main row, only for non-async outputs */}
              {!asyncMode && (
                <div className="skip-if-none-row">
                  <label
                    className="skip-if-none-toggle"
                    title="Skip downstream nodes when this output is None"
                  >
                    <span className="skip-if-none-label">skip if None</span>
                    <input
                      type="checkbox"
                      checked={v.skip_if_none === true}
                      onChange={(e) => updateOutput(i, "skip_if_none", e.target.checked)}
                    />
                    <span className="skip-if-none-track" />
                  </label>
                </div>
              )}
              <div className="node-feature-output-tag">{tagLabel}</div>
              
              <button
                className="node-feature-remove-btn"
                onClick={() => removeOutput(i)}
                title="Remove output"
              >
                ×
              </button>
            </div>
            
          </React.Fragment>
        ))}
      </div>
    </>
  );
}

export { OUT_PREFIX, ASYNC_OUT_PREFIX };

