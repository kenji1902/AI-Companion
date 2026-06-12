import React from "react";
import { Handle, Position } from "reactflow";
import { ArrowUpFromDot } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { HeaderSection } from "./features/Header/HeaderSection";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { executeNode } from "../services/api";

export const executor = {
  buildConfig(node) {
    return {
      description: node.data?.description || "",
      includeInResults: node.data?.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    return {
      description: node.data?.description || "",
      includeInResults: node.data?.includeInResults !== false,
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    return {
      description: config.description || "",
      includeInResults: config.includeInResults !== false,
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function InputNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);

  return (
    <div className={`custom-node input-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <Handle type="source" position={Position.Right} />
      <HeaderSection icon={ArrowUpFromDot} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />
      <div className="node-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
      </div>
    </div>
  );
}
