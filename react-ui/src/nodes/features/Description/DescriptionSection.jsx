import React from "react";

/**
 * Section with expand button for editing a description.
 * Use this in any node that has a collapsible "Description" section.
 */
export function DescriptionSection({ description, onEdit }) {
  return (
    <div className="node-feature-section">
      <div className="node-feature-section-header">
        <span>Description</span>
        <button
          className="node-feature-expand-btn"
          onClick={onEdit}
          title="Edit description"
        >
          ⌗
        </button>
      </div>
      <div className="node-feature-description" onClick={onEdit}>
        {description || "Click to add description..."}
      </div>
    </div>
  );
}
