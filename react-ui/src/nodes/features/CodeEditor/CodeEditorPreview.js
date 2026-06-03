import React from "react";

/**
 * Renders a clickable code preview snippet.
 * Clicking opens the full editor modal.
 */
export function CodeEditorPreview({ code, onOpen }) {
  return (
    <div className="node-feature-section">
      <div className="node-feature-section-header">
        <span>Python code</span>
        <button
          className="node-feature-expand-btn"
          onClick={onOpen}
          title="Open code editor"
        >
          ⌗
        </button>
      </div>
      <pre className="node-feature-code-preview" onClick={onOpen}>
        {code.split("\n").slice(0, 4).join("\n")}
        {code.split("\n").length > 4 ? "\n..." : ""}
      </pre>
    </div>
  );
}
