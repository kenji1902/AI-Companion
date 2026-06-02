import React, { useCallback } from "react";
import { Handle, Position } from "reactflow";
import PlayButton from "../components/PlayButton";
import { Bot } from "lucide-react";

export default function LlmNode({ data, selected }) {
  const description = data.description || "";
  const label = data.label || "LLM";
  const executing = data.executing || false;

  const updateLabel = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, label: value });
    },
    [data]
  );

  const updateDescription = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, description: value });
    },
    [data]
  );

  const openLabelModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Edit Label`,
      value: label,
      onChange: updateLabel,
    });
  }, [data, label, updateLabel]);

  const openDescModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Description`,
      value: description,
      onChange: updateDescription,
      language: "text",
    });
  }, [data, description, updateDescription]);

  return (
    <div className={`custom-node llm-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <div className="node-header">
        <div className="node-header-icon">
          <Bot size={18} strokeWidth={3} />
        </div>
        <span className="node-header-title" onClick={openLabelModal} title="Click to edit label">
          {label}
        </span>
        {data.onPlay && (
          <PlayButton
            onPlay={() => data.onPlay(data.nodeId)}
            running={data.running}
          />
        )}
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
