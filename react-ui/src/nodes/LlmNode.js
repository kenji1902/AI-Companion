import React, { useCallback } from "react";
import { Handle, Position } from "reactflow";

export default function LlmNode({ data, selected }) {
  const description = data.description || "";

  const updateDescription = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, description: value });
    },
    [data]
  );

  const openDescModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Description`,
      value: description,
      onChange: updateDescription,
      language: "text",
    });
  }, [data, description, updateDescription]);

  return (
    <div className={`custom-node llm-node ${selected ? "selected" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <div className="node-header">
        <div className="node-header-icon">AI</div>
        <span className="node-header-title">{data.label}</span>
      </div>
      <div className="node-body">
        <div className="node-desc-row">
          <p className="node-desc-text" onClick={openDescModal}>
            {description || "Click to add description..."}
          </p>
          <button
            className="node-desc-expand-btn"
            onClick={openDescModal}
            title="Edit description"
          >
            ⌗
          </button>
        </div>
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}
