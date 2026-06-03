import React from "react";
import { Handle, Position } from "reactflow";
import PlayButton from "../components/PlayButton";
import { Bot } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";

export default function LlmNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);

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