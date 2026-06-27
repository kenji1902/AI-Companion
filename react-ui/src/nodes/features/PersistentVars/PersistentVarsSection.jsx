import React from "react";

/**
 * Renders the "Persistent State Variables" section for scope nodes.
 * These are internal state variables that auto-init from _scope_state
 * and auto-save back. No handles needed — they're not connections.
 *
 * Only visible when persistentLocals is toggled ON.
 */
export function PersistentVarsSection({
  persistentVars,
  addPersistentVar,
  removePersistentVar,
  updatePersistentVar,
}) {
  return (
    <div className="node-feature-section">
      <div className="node-feature-section-header">
        <span>Persistent State</span>
        <button
          className="node-feature-add-btn"
          onClick={addPersistentVar}
          title="Add persistent state variable"
        >
          +
        </button>
      </div>
      {persistentVars.length === 0 && (
        <div className="node-feature-empty-hint">No persistent variables</div>
      )}
      {persistentVars.map((v, i) => (
        <div key={i} className="node-feature-variable-row">
          <input
            className="node-feature-var-input"
            placeholder="name"
            defaultValue={v.name}
            onBlur={(e) => updatePersistentVar(i, "name", e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
          />
          <input
            className="node-feature-var-input"
            placeholder="default"
            defaultValue={v.default}
            onBlur={(e) => updatePersistentVar(i, "default", e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
          />
          <button
            className="node-feature-remove-btn"
            onClick={() => removePersistentVar(i)}
            title="Remove persistent variable"
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
