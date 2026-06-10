import React from "react";
import { Handle, Position } from "reactflow";

const FN_PREFIX = "fn-";

/**
 * Renders:
 *   - Dynamic Handle elements for each function input
 *   - The "Function Inputs" section UI with add/remove/edit rows
 *
 * Function inputs accept "output-async" or regular output connections
 * from other nodes, executing them on-demand as inline functions.
 */
export function FunctionInputHandles({
  functionInputs,
  addFunctionInput,
  removeFunctionInput,
  updateFunctionInput,
}) {
  return (
    <>
      <div className="node-feature-section">
        <div className="node-feature-section-header">
          <span>Function Inputs</span>
          <button
            className="node-feature-add-btn"
            onClick={addFunctionInput}
            title="Add function input (accepts an upstream node output)"
          >
            +
          </button>
        </div>
        {functionInputs.length === 0 && (
          <div className="node-feature-empty-hint">
            Connect upstream nodes via function inputs for on-demand execution
          </div>
        )}
        {functionInputs.map((v, i) => (
          <div key={v.name} className="node-feature-variable-row node-feature-row-with-handle fn-handle-row">
            <Handle
              type="target"
              position={Position.Left}
              id={`${FN_PREFIX}${v.name}`}
              className="fn-handle"
            />
            <input
              className="node-feature-var-input"
              placeholder="param name"
              defaultValue={v.name}
              onBlur={(e) => updateFunctionInput(i, "name", e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            />
            <span className="node-feature-fn-tag">fn</span>
            <button
              className="node-feature-remove-btn"
              onClick={() => removeFunctionInput(i)}
              title="Remove function input"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </>
  );
}

export { FN_PREFIX };
